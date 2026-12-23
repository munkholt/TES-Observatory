"""Increase simultaneous private replays one by one. Keep recordings separate from timings."""
import argparse
import os
import time

import desktop
import resources
import simulator as sim
from audit_capacity import JOB, verify_level
from catalog import inputs, read, require, write


def children(workers):
    return [w.proc for w in workers if w.proc is not None]


def check(run, workers):
    desktop.guard(children(workers), wait=True)
    require(desktop.owned(run), "Lost live slot")
    if (run / "stop").exists() or any((w.home / "cancel").exists() for w in workers):
        raise InterruptedError("Capacity check cancelled")
    for proc in children(workers):
        sim.alive(proc)


def add(run, workers, cfg, profile, player):
    check(run, workers)
    sample = resources.admission(children(workers))
    print("Admission", len(workers) + 1, sample, flush=True)
    if sample["blocked"]:
        raise sim.AdmissionBlocked(sample)
    home = sim.JOBS / sim.new_id()
    home.mkdir(parents=True)
    write(home / "job.json", JOB)
    write(home / "expected.json", cfg)
    write(home / "calibration.json", dict(rounds=0))
    w = sim.Worker(home)
    w.rounds = 0
    workers.append(w)
    w.prepare(run, profile, player)
    check(run, workers)
    w.launch(run, children(workers))
    while True:
        check(run, workers)
        if w.loaded():
            return
        time.sleep(1)


def exercise(run, workers):
    check(run, workers)
    for w in workers:
        gate = "again-%d" % w.rounds if w.rounds else "run"
        w.rounds += 1
        write(w.home / "calibration.json", dict(rounds=w.rounds))
        w.last = time.monotonic()
        w.settle = None
        (w.home / gate).touch(exist_ok=False)
        sim.mark(w.home, "running", "level %d" % len(workers))
    verified = {}
    while len(verified) != len(workers):
        check(run, workers)
        for w in workers:
            if w.home.name in verified:
                continue
            lines = sim.log_lines(w.home, w.proc.pid)
            now = time.monotonic()
            if lines and w.progress != lines[-1]:
                w.progress, w.last = lines[-1], now
            end = JOB["start"] + w.rounds * JOB["turns"]
            if any((w.home / "TES Reports").glob("Observer-*/Turns-T%d-*-complete-*.tsv" % end)):
                if w.settle is None:
                    w.settle = now
                elif now - w.settle > 2:
                    result = sim.verify(w.home)
                    require(result["worldbuilder"], "Missing private opening export")
                    verified[w.home.name] = dict(result, pid=w.proc.pid)
                    write(w.home / "result.json", result)
            elif now - w.last > 300:
                raise TimeoutError("No progress for five minutes in " + w.home.name)
        time.sleep(0.5)
    check(run, workers)
    require(len({w.proc.pid for w in workers}) == len(workers), "Duplicate game PID")
    sample = resources.admission(children(workers))
    write(run / ("level-%02d.json" % len(workers)), dict(jobs=verified, memory=sample))
    prior = read(run / ("level-%02d.json" % (len(workers) - 1)))["jobs"] if len(workers) > 1 else {}
    verify_level(run, len(workers), prior)
    print("Verified", len(workers), "simultaneous jobs", sample, flush=True)


def calibrate(run, cfg, profile, player, through=None):
    workers = []
    outcome = dict(verified=0, stop="running", session=run.name)
    try:
        while through is None or len(workers) < through:
            add(run, workers, cfg, profile, player)
            exercise(run, workers)
            outcome["verified"] = len(workers)
            write(run / "capacity.json", outcome)
        outcome["stop"] = "requested"
    except sim.AdmissionBlocked as e:
        outcome.update(stop=e.sample["blocked"], admission=e.sample)
    except (sim.GameExit, TimeoutError) as e:
        if isinstance(e, TimeoutError) and e.errno is not None:
            outcome.update(stop="interrupted", detail=str(e))
            raise
        outcome.update(stop="crash" if isinstance(e, sim.GameExit) else "hang", detail=str(e))
    except BaseException as e:
        outcome.update(stop="interrupted", detail=str(e))
        raise
    finally:
        write(run / "capacity.json", outcome)
        print(outcome, flush=True)
        desktop.guard(children(workers), wait=True)
        for w in workers:
            w.close()
            result = w.home / "result.json"
            if result.exists() and read(result)["turns"] == w.rounds * JOB["turns"]:
                w.finish("complete", "%d verified rounds" % w.rounds)
            else:
                w.finish("cancelled" if outcome["stop"] in ("memory", "disk", "interrupted") else "failed",
                         outcome.get("detail", outcome["stop"]))
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, help="Stop after this many verified games")
    args = parser.parse_args()
    require(args.through is None or args.through > 0, "Invalid target")
    cfg = inputs(JOB)
    desktop.guard()
    require(not sim.SLOT.exists() and not next(sim.pending(), None), "Live slot or queue occupied")
    profile, player = desktop.desktop_paths()
    run = sim.RUNS / sim.new_id()
    run.mkdir(parents=True)
    desktop.claim(run)
    print("Capacity session", run.name, flush=True)
    try:
        write(run / "controller.json", dict(pid=os.getpid(), calibration=True))
        desktop.guard()
        desktop.snapshot(run, profile, player)
        outcome = calibrate(run, cfg, profile, player, args.through)
    finally:
        sim.cleanup(run, profile, player)
    if outcome["stop"] in ("crash", "hang") or (outcome["stop"] == "memory" and outcome["verified"]):
        resources.LIMIT.parent.mkdir(parents=True, exist_ok=True)
        write(resources.LIMIT, outcome)
    print("Capacity result", outcome, flush=True)


if __name__ == "__main__":
    main()
