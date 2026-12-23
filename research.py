"""Voluntary desktop contributions. No intake destination ships enabled."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import time
import subprocess
from cloudflare.client import contribute as client

HERE = Path(__file__).resolve().parent
HOME = Path(os.environ["LOCALAPPDATA"]) / "TES-Observatory/research"
SETTINGS = HOME / "consent.json"
SPOOL = HOME / "pending"
OPERATOR = HERE / "research.json"
REPORTS = Path.home() / "TES Reports"
NOTICE = ("Only new recorded intervals while watch runs. Pseudonymous IDs link sessions. "
          "The operator receives compressed economic tables and control metadata. "
          "Connections can expose your IP. Optional TES sharing permits manual review and export. "
          "Withdrawal clears pending copies, not in-flight or previously delivered data. See RESEARCH.md.")


def ticks():
    return time.time_ns() // 100 + 116444736000000000


def read(path):
    return path.read_text(encoding="utf-8-sig")


def load(path):
    return json.loads(read(path))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + client.new_id() + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


@contextmanager
def lock(name, wait=False):
    HOME.mkdir(parents=True, exist_ok=True)
    with (HOME / name).open("a+b") as f:
        f.seek(0)
        for i in range(160 if wait else 1):
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Research tool busy. Only one watcher is permitted.")
        yield  # Windows releases the byte lock on close, including abnormal exit.


def operator():
    cfg = load(OPERATOR) if OPERATOR.exists() else load(HERE / "research.example.json")
    if set(cfg) != {"operator","mod","version","build","observatory","notice","url"}:
        raise ValueError("Unexpected operator configuration")
    if cfg["url"] and not client.URL.fullmatch(cfg["url"]):
        raise ValueError("Expected an HTTPS reports endpoint")
    return cfg


# This marker belongs to one reviewed recorder. Never let a recipient
# configuration relabel an interval or revive packets from a different build.
MARKER = "wtp421-rc1"
DLL_SHA256 = "aee05aa3cb7421da21ee9047ba0fa9d38106e40c8b1c07a5319bcf9a61058e66"
PRODUCER = dict(mod="wtp",version="4.2.1",observatory="1.0.0",build=DLL_SHA256[:16])


def matches_producer(cfg):
    return all(cfg.get(k) == v for k,v in PRODUCER.items())


def current():
    # A missing or unreadable settings file during transfer cannot authorize a send.
    state = load(SETTINGS)
    if not state.get("active") or state["recipient"] != operator() or not matches_producer(state["recipient"]):
        return None
    return {**state, **state["recipient"]}


def set_consent(human, autonomous, share, accepted):
    cfg = operator()
    if not matches_producer(cfg):
        raise ValueError("This operator configuration does not match the recorder release")
    if not cfg["url"] or accepted != cfg["notice"] or not (human or autonomous):
        raise ValueError("No enabled recipient, matching notice or selected mode")
    with lock("settings.lock", True):
        previous = load(SETTINGS) if SETTINGS.exists() else {}
        same = previous.get("recipient") == cfg
        state = dict(active=True, human=human, autonomous=autonomous, share_with_tes=share,
                     recipient=cfg, epoch=client.new_id(), since=ticks(),
                     user=previous["user"] if same else client.new_id())
        write(SETTINGS, state)
        with lock("spool.lock", True):
            client.drain(SPOOL, current, limit=0)


def withdraw(reset=False):
    with lock("settings.lock", True):
        state = {}
        if not reset and SETTINGS.exists():
            try:
                state = load(SETTINGS)
            except (OSError, ValueError):
                pass
        state.update(active=False, human=False, autonomous=False, share_with_tes=False,
                     epoch=client.new_id(), since=ticks())
        write(SETTINGS, state)
        with lock("spool.lock", True):
            # Also remove corrupt packets. Never touch original TSVs.
            for pattern in ("*.packet", "*.partial-*"):
                for file in SPOOL.glob(pattern):
                    file.unlink(missing_ok=True)
            if reset:
                (HOME / "campaigns.json").unlink(missing_ok=True)


def campaign(policy, key):
    # Local aliases or save fingerprints never enter a packet.
    path = HOME / "campaigns.json"
    known = load(path) if path.exists() else {}
    lookup = hashlib.sha256((policy["user"] + "|" + key).encode()).hexdigest()
    if lookup not in known:
        known[lookup] = client.new_id()
        write(path, known)
    return known[lookup]


def matching_game(pid, loaded):
    """Check the interactive process while it is still running. All data stay local."""
    if type(pid) is not int or not 0 < pid <= 0xffffffff:
        return False
    script = """
        $ErrorActionPreference = 'Stop'
        $g = Get-Process -Id %d
        if ($g.ProcessName -ne 'Colonization' -or
            $g.SessionId -ne (Get-Process -Id $PID).SessionId) { exit 1 }
        $dll = @($g.Modules | Where-Object ModuleName -eq 'CvGameCoreDLL.dll')
        if ($dll.Count -ne 1) { exit 1 }
        $hash = (Get-FileHash -LiteralPath $dll[0].FileName -Algorithm SHA256).Hash
        if ($g.HasExited) { exit 1 }
        Write-Output $g.StartTime.ToFileTimeUtc()
        Write-Output $hash
    """ % pid
    try:
        result = subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",script],
            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW, check=True)
        started, digest = result.stdout.split()
        return 0 < int(started) <= loaded and digest.lower() == DLL_SHA256.encode("ascii")
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


class Watch:
    def __init__(self, alias=None):
        self.after = ticks()
        self.alias = alias
        self.seen = set()
        self.runs = {}
        self.campaigns = {}

    def collect(self, marker, job=None):
        policy = current()
        if not policy:
            return "disabled"
        if marker.resolve() != marker.absolute() or marker.is_symlink() or marker.stat().st_size > 2048:
            return "held"
        parts = read(marker).split()
        if len(parts) < 11 or parts[0] != MARKER or not all(v.isdecimal() for v in parts[1:]):
            return "held"
        pid, loaded, run, opened, first, last, owner, flags, batch, fixed, *others = map(int, parts[1:])
        if not (opened > max(self.after, policy["since"]) and 0 < loaded <= run <= opened <= ticks()
                and pid > 0 and 0 <= owner < 64 and flags in (1, 2, 3) and fixed in (0, 1)
                and batch == int(job is not None) and 0 <= first < last <= 100000
                and owner not in others and len(set(others)) == len(others)):
            return "held"
        mode, role, launch = {1:("human","human","normal"), 2:("autonomous","ai","observer"),
                              3:("mixed","mixed","mixed")}[flags]
        source = marker.with_suffix("")
        if source.is_symlink() or source.stat().st_size > 64*1024*1024:
            return "held"
        key = (pid, loaded, run)
        identity = (key, first, last)
        if identity in self.seen:
            return "duplicate"
        if (flags in (1,3) and not policy["human"]) or (flags in (2,3) and not policy["autonomous"]):
            return "disabled"
        if job is None and not matching_game(pid, loaded):
            return "held"
        if job is not None:
            state = load(job/"state.json")["state"]
            if state != "complete":
                return "held" if state in ("failed", "cancelled") else "waiting"
            plan, inputs = load(job/"job.json"), load(job/"inputs.json")
            if ((job/"calibration.json").exists() or plan["build"] != "observatory"
                    or pid != load(job/"process.json")["pid"] or plan.get("player",0) != owner
                    or flags != 2 or not (plan["start"] <= first < last <= plan["start"]+plan["turns"])
                    or fixed != int(plan.get("seed",421)>0)
                    or inputs["overlay"]["Assets/CvGameCoreDLL.dll"] != DLL_SHA256
                    or source.parent.resolve() != Path(load(job/"result.json")["reports"]).resolve()):
                return "held"
            save_id = campaign(policy, "save:" + inputs["save_sha256"])
            launch = "batch"
            key = (job.name,) + key
        elif self.alias:
            save_id = campaign(policy, "alias:" + self.alias)
        else:
            save_id = self.campaigns.setdefault((policy["user"],pid,loaded), client.new_id())
        actors = {str(owner):role, **{str(p):"ai" for p in others}}
        if flags == 2 and not job and source.parent.parent != REPORTS:
            return "held"
        with source.open(encoding="utf-8-sig", newline="") as stream:
            meta = dict(PRODUCER, user=policy["user"], notice=policy["notice"])
            meta.update(schema=client.SPEC["schema"],save=save_id,
                        run=self.runs.setdefault((policy["epoch"],key),client.new_id()),
                        batch=client.new_id(),mode=mode,launch=launch,start=first,end=last,
                        original=owner,actors=actors,coverage="all" if flags==2 else "own",
                        seedPolicy="fixed" if fixed else "unknown",mapSize=None,speed=None,difficulty=None,
                        sharing="tes-approved" if policy["share_with_tes"] else "operator")
            result = client.enqueue(SPOOL, policy, stream, meta)
        self.seen.add(identity)
        return result

    def candidates(self):
        for pattern in ("TES-*.tsv.ready","Observer-*/TES-*.tsv.ready"):
            for path in REPORTS.glob(pattern):
                yield path, None
        settings = HERE/"settings.json"
        if settings.exists():
            jobs = Path(load(settings)["data"])/"jobs"
            for job in jobs.glob("*"):
                if not job.is_dir() or job.is_symlink() or job.is_junction():
                    continue
                if job.stat().st_ctime_ns // 100 + 116444736000000000 <= self.after:
                    continue
                for path in job.glob("TES Reports/Observer-*/TES-*.tsv.ready"):
                    yield path, job

    def loop(self):
        done = set()
        while True:
            try:
                if current():
                    for path, job in self.candidates():
                        if path in done or path.stat().st_mtime_ns // 100 + 116444736000000000 <= self.after:
                            continue
                        try:
                            with lock("spool.lock", True):
                                outcome = self.collect(path,job)
                        except (ValueError, KeyError, TypeError, IndexError):
                            outcome = "held"
                        except OSError:
                            continue
                        if outcome != "waiting":
                            done.add(path)
                            print("Interval", outcome, flush=True)
                with lock("spool.lock", True):
                    counts = client.drain(SPOOL, current, limit=1)
                    if any(counts.values()):
                        print(counts,flush=True)
            except (OSError,ValueError,KeyError,TypeError,RuntimeError) as error:
                print("Local processing paused. Check settings and queue.",type(error).__name__,flush=True)
            time.sleep(30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    enable = sub.add_parser("enable")
    for option in ("human","autonomous","share-with-tes"):
        enable.add_argument("--"+option,action="store_true")
    enable.add_argument("--accept",required=True)
    sub.add_parser("status")
    sub.add_parser("withdraw")
    sub.add_parser("reset")
    sub.add_parser("watch").add_argument("--campaign",help="Optional local alias for one interactive campaign")
    args = parser.parse_args()
    if args.action in ("withdraw","reset"):
        withdraw(args.action=="reset")
        print("Contributions off. Pending packets removed.")
        return
    print(NOTICE)
    print("Recipient",operator())
    if args.action=="enable":
        set_consent(args.human,args.autonomous,args.share_with_tes,args.accept)
    policy = current() if SETTINGS.exists() else None
    print({k:policy[k] for k in ("human","autonomous","share_with_tes","user")} if policy else "Off")
    print("Pending",sum(1 for _ in SPOOL.glob("*.packet")))
    if args.action=="watch":
        if not policy:
            raise ValueError("No active consent for this recipient")
        with lock("watch.lock"):
            Watch(args.campaign).loop()


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,RuntimeError) as exc:
        raise SystemExit(str(exc))

