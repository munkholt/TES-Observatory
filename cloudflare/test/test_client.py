from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED
import io, os
from pathlib import Path
import tempfile

from client.contribute import drain, enqueue, make_report, post, new_id


class ClientTests(TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.meta=dict(schema=1,mod="wtp",version="4.2.1",observatory="0.1.0",build="223ca00c",
                       user=new_id(),save=new_id(),run=new_id(),batch=new_id(),mode="human",
                       launch="normal",start=209,end=214,notice="v1",sharing="operator",
                       actors={"0":"human","1":"ai"},original=0,coverage="all",
                       mapSize=None,speed=None,difficulty=None,seedPolicy="unknown")
        self.policy=dict(mod="wtp",user=self.meta["user"],notice="v1",epoch=new_id(),
                         human=True,autonomous=False,share_with_tes=False,
                         url="https://example.invalid/v1/reports")
        self.tsv=("kind\towner\tcity_id\tfounded\tstart\tend\tscope\tcode\tpopulation\tfood_missing\tstock\tcity\tx\n"
                  "report\t\t\t\t209\t214\tall\t\t\t\t\tSECRET\t\n"
                  "yield\t0\t8192\t3\t209\t214\tall\tYIELD_FOOD\t\t\t0\tSECRET\t45678\n"
                  "city\t0\t8192\t3\t209\t214\tall\t\t49\t2\t\tSECRET\t45678\n")

    def queue(self,**params):
        return enqueue(self.folder,self.policy,io.StringIO(self.tsv),self.meta,**params)

    def test_sample_before_packaging(self):
        def sample(amount):
            header, report, goods, city = self.tsv.splitlines()
            return io.StringIO("\n".join([header+"\tfood_checks\tfood_low\tfood_zero\tfood_shortages\tfood_first_short",
                                        report+"\t"*5, goods+"\t"*5,
                                        city.replace("\t2\t","\t"+amount+"\t")+"\t5\t-37\t0\t4\t210"]))
        make_report(sample("107"), self.meta)
        for value in ("", "0", "39", "149"):
            with self.assertRaises(ValueError):
                make_report(sample(value), self.meta)

    def test_first_shortage(self):
        from itertools import product
        from client.food import check_food
        # Derive possible totals by enumeration, independent of the reader formula.
        for count in range(1, 6):
            for worst in range(1, 7):
                possible = {(seq[0], sum(seq)) for seq in product(range(1, worst+1), repeat=count)
                            if max(seq) == worst}
                for first in range(worst+2):
                    for total in range(count*worst+2):
                        row = dict(start="209", end="214", food_first_short="210",
                                   food_checks="5", food_shortages=str(count), food_zero="0",
                                   food_low=str(-worst), food_missing=str(total),
                                   short_stock="3", short_growth_net=str(-3-first))
                        if (first,total) in possible:
                            check_food(row)
                        else:
                            with self.assertRaises(ValueError):
                                check_food(row)

    def test_strip(self):
        with ZipFile(io.BytesIO(make_report(io.StringIO(self.tsv),self.meta))) as z:
            self.assertEqual(z.namelist(),["manifest.json","city.tsv","yield.tsv"])
            for i in z.infolist():
                self.assertEqual(i.compress_type,ZIP_DEFLATED)
                self.assertEqual(i.date_time,(1980,1,1,0,0,0))
                self.assertNotIn(b"SECRET",z.read(i))
                self.assertNotIn(b"45678",z.read(i))
            row=z.read("city.tsv").decode().splitlines()
            self.assertEqual(row[1].split("\t")[row[0].split("\t").index("food_missing")],"2")

    def test_no_consent(self):
        self.policy["human"]=False
        self.assertEqual(self.queue(),"disabled")
        self.assertEqual(list(self.folder.iterdir()),[])

    def test_scope_and_mode(self):
        self.meta.update(mode="mixed",launch="mixed",actors={"0":"mixed"},sharing="tes-approved")
        self.assertEqual(self.queue(),"disabled")
        self.policy["autonomous"]=True
        self.assertEqual(self.queue(),"disabled")
        self.policy["share_with_tes"]=True
        self.assertEqual(self.queue(),"queued")
        self.policy["share_with_tes"]=False
        self.assertEqual(drain(self.folder,lambda:self.policy,self.fail)["discarded"],1)

    def test_withdrawal_or_changed_recipient(self):
        for changed in [None,dict(self.policy,url="https://other.invalid/v1/reports"),
                        dict(self.policy,notice="v2"),dict(self.policy,epoch=new_id())]:
            self.assertEqual(self.queue(),"queued")
            self.assertEqual(drain(self.folder,lambda:changed,self.fail)["discarded"],1)

    def test_retry_and_ack(self):
        self.assertEqual(self.queue(max_pending=6),"full")
        self.assertEqual(self.queue(),"queued")
        self.assertEqual(self.queue(),"queued")
        state=lambda:self.policy
        self.assertEqual(drain(self.folder,state,lambda *a:"retry")["retry"],1)
        self.assertEqual(drain(self.folder,state,self.fail)["ack"],0)
        os.utime(next(self.folder.glob("*.packet")),(1,1))
        self.assertEqual(drain(self.folder,state,lambda *a:"ack")["ack"],1)
        self.assertFalse(list(self.folder.iterdir()))

    def test_damaged_packet(self):
        self.queue()
        next(self.folder.glob("*.packet")).write_bytes(b"bad")
        self.assertEqual(drain(self.folder,lambda:self.policy,self.fail)["rejected"],1)

    def test_untrusted_content(self):
        for changed in [self.tsv.replace("YIELD_FOOD","YIELD_JOE"), self.tsv.replace("\t49\t","\t=2+2\t"),
                        self.tsv.replace("209","99"),self.tsv.replace("city\t0","city\t2")]:
            with self.assertRaises(ValueError):
                make_report(io.StringIO(changed),self.meta)
        with self.assertRaises(ValueError):
            make_report(io.StringIO(self.tsv),dict(self.meta,login="PRIVATE"))

    def test_https_only(self):
        with patch("urllib.request.build_opener") as opener:
            for url in ["http://example.invalid/v1/reports","https://name@host/v1/reports","https://target/v1/reports?id=2"]:
                with self.assertRaises(ValueError):
                    post(url,b"test")
            opener.assert_not_called()
