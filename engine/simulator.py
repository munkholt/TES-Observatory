"""TES local simulator. Check, queue and run private replays from a real Windows session."""
import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid

# Reuse the distributed reader for structural verification before admitting evidence.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from observer import read_report
import desktop
import resources
from catalog import BUILDS, MOD, ROOT, SLOT, digest, inputs, read, require, stage, validate, write

JOBS = ROOT / "jobs"
RUNS = ROOT / "runs"
TERMINAL = {"complete", "failed", "cancelled"}


def new_id():
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S%f") + "-" + uuid.uuid4().hex[:8]


def directory(parent, key):
    require(re.fullmatch(r"\d{8}-\d{12}-[0-9a-f]{8}", key), "Invalid ID")
    path = parent / key
    require(path.is_dir() and not desktop.linked(path), "Unknown or linked folder " + key)
    return path


def status(home):
    return read(home / "state.json")


def mark(home, state, detail=""):
    write(home / "state.json", dict(state=state, detail=detail))
    print(home.name, state, detail, flush=True)


def queue(batch):
    require(isinstance(batch, list) and batch, "Supply a nonempty JSON list")
    return [(job, inputs(job)) for job in batch]


def submit(checked):
    JOBS.mkdir(parents=True, exist_ok=True)
    homes = []
    for job, cfg in checked:
        home = JOBS / new_id()
        home.mkdir()
        write(home / "job.json", job)
        write(home / "expected.json", cfg)
        homes.append(home)
    for home in homes:
        mark(home, "queued")
    return homes


def all_jobs():
    for state in sorted(JOBS.glob("*/state.json")):
        yield directory(JOBS, state.parent.name)


def pending(only=None):
    if only is not None:
        require(isinstance(only, Path) and only == directory(JOBS, only.name),
                "Expected one existing job in this queue")
    for home in (all_jobs() if only is None else (only,)):
        if status(home)["state"] == "queued":
            if (home / "cancel").exists():
                mark(home, "cancelled")
            else:
                yield home


def log_lines(home, pid):
    file = home / "events.txt"
    if not file.exists():
        return []
    rows = file.read_text(encoding="utf-8").splitlines()
    if any(" error " in line for line in rows):
        raise ValueError("Game callback failed. See events.txt")
    prefix = str(pid) + " "
    require(all(line.startswith(prefix) for line in rows), "Another process wrote this log")
    return [line[len(prefix):] for line in rows]


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as src:
        yield from csv.DictReader(src, delimiter="\t")


def seed_note(home, job):
    if job["build"] != "full19v" and job.get("seed", 421):
        return "Observer seed %d" % job.get("seed", 421)
    world = home / "WBQuickSave.ColonizationWBSave"
    if world.is_file() and b"Option=GAMEOPTION_NEW_RANDOM_SEED" in world.read_bytes():
        return "New seed on reload. Outcome comparisons are unpaired."
    return "Game default. No controlled observer seed."


def verify_light(reports, job, start, count):
    end = start + count
    label = "-S%d-P%d-T%d-N%d-" % (job.get("seed", 421), job.get("player", 0), start, count)
    require(label in reports.name, "Observer folder mismatch")
    require(len(list(reports.glob("TES-T%d-*-baseline.tsv" % start))) == 1, "Missing baseline")
    baseline, = reports.glob("TES-T%d-*-baseline.tsv" % start)
    require(read_report(baseline, True)[0] == (start, start), "Incorrect baseline window")
    previous = start
    ends = []
    for n in sorted(set(range(start + 5, end + 1, 5)) | {end}):
        suffix = "complete" if n == end else "interval"
        spec = "T%d-*-%s-*.tsv" % (n, suffix)
        economy, = reports.glob("TES-" + spec)
        turn_file, = reports.glob("Turns-" + spec)
        require(read_report(economy, False)[0] == (previous, n), "Incorrect economy window")
        previous = n
        ends.extend(int(row["end"]) for row in table(turn_file) if not row["good"])
    require(ends == list(range(start + 1, end + 1)), "Unexpected turn records")


def verify(home):
    job = validate(read(home / "job.json"))
    cfg, proc = read(home / "inputs.json"), read(home / "process.json")
    start, count = job["start"], job["turns"]
    calibration = home / "calibration.json"
    rounds = read(calibration)["rounds"] if calibration.exists() else 1
    require(type(rounds) is int and rounds >= 1 and
            (not calibration.exists() or job["build"] == "observatory"), "Invalid calibration")
    end = start + count * rounds
    full = job["build"] == "full19v"
    require(digest(home / "input.ColonizationSave") == cfg["input_sha256"], "Input copy changed")
    require(Path(proc["dll"]) == MOD.parent / cfg["mod"] / "Assets/CvGameCoreDLL.dll", "Incorrect game DLL")
    require(cfg["overlay"] == read(home / "expected.json")["overlay"], "Unexpected build manifest")
    events = log_lines(home, proc["pid"])
    expected = ["init " + cfg["mod"], "ready %d" % start]
    for base in range(start, end, count):
        expected.append("started")
        expected += ["turn %d" % n for n in range(base, base + count)]
    if full:
        expected.append("complete %d" % end)
    require(events == expected, "Unexpected event sequence")
    if full:
        for n in sorted(set(range(start + 5, end + 1, 5)) | {end}):
            for kind in ("economy", "heat", "works", "supply"):
                file = home / ("%s-T%d.tsv" % (kind, n))
                require(file.stat().st_size > 0, "Empty " + file.name)
            row = next(table(home / ("economy-T%d.tsv" % n)))
            require(row["kind"] == "report" and int(row["turn"]) == n - 1, "Wrong Full report boundary")
        reports = home
    else:
        folders = list((home / "TES Reports").glob("Observer-*"))
        require(len(folders) == rounds, "Unexpected observer report count")
        for base in range(start, end, count):
            folder, = [f for f in folders if "-T%d-N" % base in f.name]
            verify_light(folder, job, base, count)
        reports = folders[0] if rounds == 1 else home / "TES Reports"
    return dict(build=job["build"], first=start, last=end, turns=end-start, reports=str(reports),
                worldbuilder=(home / "WBQuickSave.ColonizationWBSave").exists(),
                random_state=seed_note(home, job))


class AdmissionBlocked(Exception):
    def __init__(self, sample):
        self.sample = sample
        super().__init__("Launch deferred: " + json.dumps(sample))


class GameExit(Exception):
    pass


def alive(proc):
    code = proc.poll()
    if code == 0:
        raise InterruptedError("Game %d was closed" % proc.pid)
    if code is not None:
        raise GameExit("Game %d exited with code %d" % (proc.pid, code))


class Worker:
    def __init__(self, home):
        self.home = home
        self.job = validate(read(home / "job.json"))
        self.proc = None
        self.finished = False
        self.progress = ""
        self.last = time.monotonic()
        self.settle = None

    def prepare(self, run, profile, player):
        self.profile = profile
        cfg = inputs(self.job)
        require(cfg == read(self.home / "expected.json"), "Frozen inputs changed in queue")
        name = "TES" + uuid.uuid4().hex[:len(cfg["original"]) - 3]
        self.dest = MOD.parent / name
        require(not self.dest.exists(), "Name collision")
        write(self.home / "owner.json", dict(session=run.name, mod=name))
        mark(self.home, "staging", name)
        stage(self.job, self.home, self.dest, cfg, profile, player)

    def launch(self, run, others):
        desktop.guard(others)
        require(desktop.owned(run), "Lost live slot")
        if self.cancelled():
            return
        sample = resources.admission(others)
        write(self.home / "admission.json", sample)
        if sample["blocked"]:
            raise AdmissionBlocked(sample)
        if self.job["start"] == 0:
            desktop.isolate_autosaves(run, self.profile)
            desktop.guard(others)
            require(desktop.owned(run), "Lost live slot")
        self.proc = desktop.launch(self.job, self.home, self.dest)
        pid = self.proc.pid
        write(self.home / "process.json", dict(pid=pid))
        mark(self.home, "loading", str(pid))
        self.last = time.monotonic()

    def loaded(self):
        alive(self.proc)
        pid = self.proc.pid
        rows = log_lines(self.home, pid)
        if rows and rows[-1].startswith("ready "):
            require(rows == ["init " + self.dest.name, "ready %d" % self.job["start"]], "Wrong opening")
            dll = desktop.verify_dll(self.proc, self.dest)
            write(self.home / "process.json", dict(pid=pid, dll=dll))
            mark(self.home, "ready", str(pid))
            return True
        if time.monotonic() - self.last > 300:
            raise TimeoutError("Game failed to reach starting turn")
        return False

    def cancelled(self):
        if (self.home / "cancel").exists():
            self.finish("cancelled")
            return True
        return False

    def finish(self, state, reason=""):
        self.finished = True
        mark(self.home, state, reason)

    def poll(self):
        if self.cancelled():
            return
        alive(self.proc)
        lines = log_lines(self.home, self.proc.pid)
        now = time.monotonic()
        if lines and lines[-1] != self.progress:
            self.last, self.progress = now, lines[-1]
            mark(self.home, "running", self.progress)
        if now - self.last > 300:
            raise TimeoutError("No turn progress for five minutes")
        done = bool(lines and lines[-1].startswith("complete ")) if self.job["build"] == "full19v" else any(
            (self.home / "TES Reports").glob("Observer-*/Turns-*-complete-*.tsv"))
        if done:
            if self.settle is None:
                self.settle = now
            elif now - self.settle > 2:
                summary = verify(self.home)
                write(self.home / "result.json", summary)
                print(self.home.name, summary["random_state"], summary["reports"], flush=True)
                self.finish("complete", "T%d to T%d" % (summary["first"], summary["last"]))

    def close(self):
        if self.proc is not None and self.proc.poll() is None:
            # Popen retains the original Windows process handle even if a PID is reused.
            self.proc.terminate()
            self.proc.wait(timeout=20)


def next_job(active, limit, *, only=None):
    if len(active) >= limit or any(w.job.get("exclusive") for w in active):
        return None
    home = next(pending(only), None)
    if active and home and read(home / "job.json").get("exclusive"):
        return None
    return home


def dispatch(run, profile, player, limit, *, only=None):
    """Serialize loading, watch running jobs during loads, refill as soon as possible."""
    active = []
    failed = False
    previous = None
    blocked = None

    def children():
        return [w.proc for w in active if w.proc is not None]

    def retire(w):
        desktop.guard(children(), wait=True)
        w.close()
        if hasattr(w, "dest"):
            desktop.remove_mod(w.home, w.dest.name)
        active.remove(w)

    def record(w, phase):
        nonlocal previous
        event = dict(job=w.home.name, phase=phase, active=[a.home.name for a in active],
                     utc=datetime.now(timezone.utc).isoformat())
        with (run / "dispatch.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
        previous = None

    try:
        while True:
            desktop.guard(children(), wait=True)
            require(desktop.owned(run), "Lost live slot")
            if (run / "stop").exists():
                raise InterruptedError("Controller stopped")
            for w in list(active):
                try:
                    if not w.cancelled():
                        if w.phase == "loading" and w.loaded():
                            w.phase = "ready"
                        if w.phase == "running":
                            w.poll()
                except InterruptedError:
                    raise
                except Exception as e:
                    w.finish("failed", str(e))
                if w.finished:
                    failed |= status(w.home)["state"] != "complete"
                    record(w, status(w.home)["state"])
                    retire(w)
            loading = any(w.phase == "loading" for w in active)
            home = None if loading else next_job(active, limit, only=only)
            if home:
                sample = resources.admission(children())
                if not sample["blocked"]:
                    w = Worker(home)
                    w.phase = "loading"
                    active.append(w)
                    try:
                        w.prepare(run, profile, player)
                        if (run / "stop").exists():
                            raise InterruptedError("Controller stopped during staging")
                        w.launch(run, children())
                        if not w.finished:
                            record(w, "loading")
                            loading = True
                        blocked = None
                    except AdmissionBlocked as e:
                        # Keep this exact request at the head of the queue.
                        sample = e.sample
                        retire(w)
                        mark(home, "queued", "Waiting for " + sample["blocked"])
                    except InterruptedError:
                        raise
                    except Exception as e:
                        w.finish("failed", str(e))
                        failed = True
                        record(w, "failed")
                        retire(w)
                        continue
                if sample["blocked"]:
                    if blocked != (home, sample["blocked"]):
                        blocked = (home, sample["blocked"])
                        write(run / "deferred.json", dict(job=home.name, **sample))
                        print("Deferring", home.name, sample, flush=True)
                    if not active:
                        return 2
            # Hold the first group until full or out of eligible work. Later
            # arrivals start as soon as their own opening is verified.
            if not loading or any(w.phase == "running" for w in active):
                for w in active:
                    if w.phase == "ready" and not w.cancelled():
                        w.phase = "running"
                        w.last = time.monotonic()
                        (w.home / "run").touch(exist_ok=False)
                        record(w, "released")
            if not active:
                return int(failed)
            state = {w.home.name: status(w.home) for w in active}
            if state != previous:
                with (run / "progress.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(state) + "\n")
                previous = state
            time.sleep(0.5)
    finally:
        desktop.guard(children(), wait=True)
        for w in active:
            w.close()
            if not w.finished:
                w.finish("failed", "Controller interrupted")


def cleanup(run, profile, player):
    desktop.guard(wait=True)
    require(desktop.owned(run), "Lost live slot")
    mods = set()
    for home in all_jobs():
        if (home / "owner.json").exists():
            owner = read(home / "owner.json")
            if owner["session"] == run.name:
                desktop.remove_mod(home, owner["mod"])
                mods.add(owner["mod"])
                # A second admission check can defer a staged job. Preserve its
                # original queue position after disposing of its private mod.
                if status(home)["state"] not in TERMINAL | {"queued"}:
                    mark(home, "failed", "Interrupted session")
    desktop.restore_autosaves(run, profile, mods)
    if (run / "before.json").exists() and (run / "before").exists():
        print("Shared files", desktop.restore(run, profile, player), flush=True)
    desktop.release(run)


def work(workers, *, only=None):
    if not next(pending(only), None):
        print("Queue empty")
        return 0
    if SLOT.exists():
        slot = read(SLOT)
        if slot["owner"] == desktop.OWNER and slot["task"].startswith("TES simulator "):
            controller = RUNS / slot["task"].split()[-1] / "controller.json"
            if controller.is_file() and read(controller).get("calibration"):
                print("Capacity check in progress. Jobs remain queued. Use work after release.")
                return 2
            print("Queued for the current simulator. Check status and use work if the controller has stopped.")
            return 0
        print("Live slot occupied. Jobs remain queued. Use work after release.")
        return 2
    profile, player = desktop.desktop_paths()
    run = RUNS / new_id()
    run.mkdir(parents=True)
    desktop.claim(run)
    print("Session", run.name, flush=True)
    try:
        write(run / "controller.json", dict(pid=os.getpid(), workers=workers))
        desktop.guard()
        desktop.snapshot(run, profile, player)
        return dispatch(run, profile, player, workers, only=only)
    finally:
        cleanup(run, profile, player)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("check", "submit", "run", "work", "status", "cancel", "verify", "recover", "stop", "builds"):
        sub = actions.add_parser(name)
        if name in ("check", "submit", "run"):
            sub.add_argument("plan", type=Path, nargs="?", help="JSON array, or supply --build --start --turns")
            sub.add_argument("--build", choices=BUILDS)
            for key in ("start", "turns", "seed", "player", "town"):
                sub.add_argument("--" + key, type=int)
            sub.add_argument("--save")
            sub.add_argument("--label")
            sub.add_argument("--exclusive", action="store_true", default=None)
        if name in ("run", "work"):
            sub.add_argument("--workers", type=int, help="Concurrency limit, defaults to local calibration or two")
        if name in ("verify", "cancel", "recover", "stop"):
            sub.add_argument("id")
    args = parser.parse_args(argv)
    if args.action == "builds":
        for build, (package, pin) in BUILDS.items():
            print(build, package, pin)
    elif args.action == "status":
        print("Capacity", read(resources.LIMIT) if resources.LIMIT.exists() else "Uncalibrated. Default 2, maximum 8")
        print("Available resources in MiB", resources.available())
        print(read(SLOT) if SLOT.exists() else "Live slot free")
        for home in all_jobs():
            print(home.name, status(home), read(home / "job.json"))
    elif args.action in ("verify", "cancel"):
        home = directory(JOBS, args.id)
        if args.action == "verify":
            print(verify(home))
        else:
            require(status(home)["state"] not in TERMINAL, "Already finished")
            (home / "cancel").touch()
            if status(home)["state"] == "queued":
                mark(home, "cancelled")
    elif args.action == "stop":
        run = directory(RUNS, args.id)
        require(desktop.owned(run), "Session does not own the slot")
        (run / "stop").touch()
        print("Stop requested for", run.name)
    elif args.action == "recover":
        run = directory(RUNS, args.id)
        require(desktop.owned(run), "Session does not own the slot")
        pid = int(read(run / "controller.json")["pid"])
        require(desktop.ps("if (Get-Process -Id %d -ErrorAction SilentlyContinue) {'active'}" % pid) != "active",
                "The controller is still running")
        cleanup(run, *desktop.desktop_paths())
    else:
        if args.action in ("work", "run"):
            workers = resources.worker_count(args.workers)
        if args.action != "work":
            single = {k: v for k, v in vars(args).items() if k not in ("plan", "action", "workers") and v is not None}
            require(bool(single) != bool(args.plan), "Use either a plan file or one job's options")
            checked = queue([single] if single else read(args.plan))
            for job, cfg in checked:
                print(job["build"], "T%d +%d" % (job["start"], job["turns"]), cfg["save_sha256"][:12])
            if args.action == "check":
                return 0
            submit(checked)
            if args.action == "submit":
                return 0
        return work(workers)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print("Simulator stopped:", str(error), file=sys.stderr)
        sys.exit(1)
