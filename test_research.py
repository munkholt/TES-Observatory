"""Synthetic tests only. Never read a player profile or contact a collector."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import research as r

class Consent(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key,rel in dict(HOME="local", SETTINGS="local/settings.json", SPOOL="local/spool",
                            REPORTS="reports", OPERATOR="operator.json", HERE=".").items():
            self.enterContext(patch.object(r,key,self.root/rel))
        self.game = self.enterContext(patch.object(r,"matching_game",return_value=True))
        self.clock = 110
        self.enterContext(patch.object(r,"ticks",lambda:self.clock))
        self.operator = dict(mod="wtp",version="4.2.1",build=r.PRODUCER["build"],notice="v1",
                             url="https://example.invalid/v1/reports",operator="fixture",observatory="1.0.0")
        r.write(r.OPERATOR,self.operator)
        self.watch = r.Watch()

    def mark(self, flags=1, job=None, pid=33, opened=115, run=113):
        folder = r.REPORTS if not job else job/"TES Reports"
        if flags==2:
            folder=folder/"Observer-fixture"
        folder.mkdir(parents=True,exist_ok=True)
        path=folder/("TES-%s.tsv.ready"%pid)
        path.write_text(f"wtp421-rc1 {pid} 112 {run} {opened} 209 214 0 {flags} {int(bool(job))} {int(flags==2)}")
        scope = "all" if flags==2 else "own"
        path.with_suffix("").write_text(
            "kind\towner\tcity_id\tfounded\tstart\tend\tscope\tcode\tpopulation\tfood_missing\tstock\tcity\n"
            f"report\t\t\t\t209\t214\t{scope}\t\t\t\t\tSECRET\n"
            f"yield\t0\t8192\t3\t209\t214\t{scope}\tYIELD_FOOD\t\t\t0\tSECRET\n"
            f"city\t0\t8192\t3\t209\t214\t{scope}\t\t49\t2\t\tSECRET\n", encoding="utf-8")
        if job:
            r.write(job/"job.json",dict(build="observatory",start=209,turns=5))
            r.write(job/"inputs.json",dict(save_sha256="a"*64,overlay={"Assets/CvGameCoreDLL.dll":r.DLL_SHA256}))
            r.write(job/"process.json",dict(pid=pid))
            r.write(job/"result.json",dict(reports=str(folder)))
            r.write(job/"state.json",dict(state="complete"))
        self.clock=120
        return path

    def read_packets(self):
        items=[]
        for p in r.SPOOL.glob("*.packet"):
            with zipfile.ZipFile(p) as z:
                self.assertTrue(all(i.compress_type==zipfile.ZIP_DEFLATED for i in z.infolist()))
                self.assertNotIn(b"SECRET",b"".join(z.read(n) for n in z.namelist()))
                items.append(json.loads(z.read("manifest.json")))
        return items

    def test_interactive_mismatch(self):
        r.set_consent(True,True,False,"v1")
        self.game.return_value=False
        for mode in (1,2,3):
            self.assertEqual(self.watch.collect(self.mark(mode)),"held")
        self.assertFalse(self.read_packets())
        self.game.return_value=True
        self.assertEqual(self.watch.collect(self.mark(1)),"queued")
        self.assertEqual(self.read_packets()[0]["build"],r.DLL_SHA256[:16])

    def test_wrong_recorder_never_queues(self):
        for field in ("build","mod","version","observatory"):
            wrong = dict(self.operator, **{field:"a"*16})
            r.write(r.OPERATOR,wrong)
            with self.assertRaises(ValueError):
                r.set_consent(True,True,False,"v1")
            # A grant saved by a previous version cannot authorize this build either.
            r.write(r.SETTINGS,dict(active=True,recipient=wrong))
            for flags,job in [(1,None),(2,self.root/"batch")]:
                self.assertEqual(self.watch.collect(self.mark(flags,job),job),"disabled")
        self.assertFalse(self.read_packets())

    def test_batch_wrong_full_hash(self):
        r.set_consent(False,True,False,"v1")
        job=self.root/"other"
        marker=self.mark(2,job)
        inputs=r.load(job/"inputs.json")
        inputs["overlay"]["Assets/CvGameCoreDLL.dll"]=r.DLL_SHA256[:16]+"0"*48
        r.write(job/"inputs.json",inputs)
        self.assertEqual(self.watch.collect(marker,job),"held")
        self.assertFalse(self.read_packets())

    def test_scopes_and_history(self):
        r.withdraw()
        self.assertEqual(self.watch.collect(self.mark()),"disabled")
        r.set_consent(True,False,False,"v1")
        self.assertEqual(self.watch.collect(self.mark()),"held")
        self.clock=110
        r.set_consent(True,False,False,"v1")
        self.assertEqual(self.watch.collect(self.mark(3)),"disabled")
        self.assertEqual(self.watch.collect(self.mark(2)),"disabled")
        self.assertEqual(self.watch.collect(self.mark(4)),"held")
        self.assertEqual(self.watch.collect(self.mark()),"queued")
        self.assertEqual(self.read_packets()[0]["mode"],"human")

    def test_mixed_and_change(self):
        r.set_consent(True,True,True,"v1")
        self.assertEqual(self.watch.collect(self.mark(3)),"queued")
        manifest=self.read_packets()[0]
        self.assertEqual((manifest["mode"],manifest["actors"],manifest["sharing"]),("mixed",{"0":"mixed"},"tes-approved"))
        r.set_consent(True,True,False,"v1")
        self.assertFalse(self.read_packets())
        self.assertEqual(self.watch.collect(self.mark(3)),"held")
        r.write(r.OPERATOR,{**self.operator,"notice":"v2"})
        self.assertIsNone(r.current())

    def test_parallel(self):
        r.set_consent(False,True,False,"v1")
        for i in (0,1):
            job=self.root/str(i)
            marker=self.mark(2,job,30+i)
            self.assertEqual(self.watch.collect(marker,job),"queued")
            self.assertEqual(self.watch.collect(marker,job),"duplicate")
        x,y=self.read_packets()
        self.assertEqual(x["save"],y["save"])
        self.assertNotEqual(x["run"],y["run"])
        self.assertNotEqual(x["batch"],y["batch"])
        self.assertEqual(x["launch"],"batch")
        job=self.root/"wrong"
        marker=self.mark(2,job,77)
        r.write(job/"process.json",dict(pid=1))
        self.assertEqual(self.watch.collect(marker,job),"held")

    def test_withdraw_offline(self):
        r.set_consent(True,False,False,"v1")
        m=self.mark()
        self.watch.collect(m)
        self.assertEqual(r.client.drain(r.SPOOL,r.current,lambda *_:"retry")["retry"],1)
        self.assertEqual(len(self.read_packets()),1)
        r.withdraw()
        self.assertFalse(self.read_packets())
        self.assertTrue(m.with_suffix("").is_file())
        self.assertIsNone(r.current())

    def test_campaign_and_lock(self):
        r.set_consent(True,True,False,"v1")
        with r.lock("watch.lock"):
            with self.assertRaises(RuntimeError):
                with r.lock("watch.lock"):
                    self.fail()
        a=r.campaign(r.current(),"alias:1")
        self.assertEqual(a,r.campaign(r.current(),"alias:1"))
        r.withdraw(reset=True)
        r.set_consent(True,True,False,"v1")
        self.assertNotEqual(a,r.campaign(r.current(),"alias:1"))
        r.write(r.OPERATOR,{**self.operator,"url":""})
        self.assertIsNone(r.current())
        with self.assertRaises(ValueError):
            r.set_consent(True,False,False,"v1")


class ProcessIdentity(unittest.TestCase):
    def test_digest_and_pid_reuse(self):
        with patch.object(r.subprocess,"run") as process:
            for start,sha,ok in [(5,r.DLL_SHA256,True),(12,r.DLL_SHA256,False),
                                 (5,"a"*64,False),(5,"",False)]:
                process.return_value.stdout=f"{start} {sha}".encode()
                self.assertEqual(r.matching_game(42,10),ok)
            process.side_effect=OSError()
            self.assertFalse(r.matching_game(42,10))
