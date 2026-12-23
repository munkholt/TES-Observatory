"""Recheck a capacity session from local files, including actual overlap of the exports."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from catalog import CONFIG, MOD, digest, read, require
import simulator as sim

JOB = dict(build="observatory", start=CONFIG.get("start", 0), player=CONFIG.get("player", 0), town=-1, turns=5, seed=421, label="Capacity check")


def report_digest(path):
    """Include the schema, ordering and every value except the instrumentation clocks."""
    digest = hashlib.sha256()
    with path.open(encoding="utf-8-sig", newline="") as src:
        rows = csv.reader(src, delimiter="\t")
        header = next(rows)
        keep = [i for i, name in enumerate(header) if name != "ms" and not name.endswith("_us")]
        def append(row):
            require(len(row) == len(header), "Wrong column count in " + path.name)
            digest.update(json.dumps([row[i] for i in keep], ensure_ascii=True).encode("ascii") + b"\n")
        append(header)
        for row in rows:
            append(row)
    return digest.hexdigest()


def verify_level(run, n, previous, references=None):
    record = read(run / ("level-%02d.json" % n))
    rows = record["jobs"]
    require(len(rows) == n and previous.keys() < rows.keys(), "Expected one new worker")
    require(len({r["pid"] for r in rows.values()}) == n, "Reused process")
    starts, finishes = [], []
    for key, row in rows.items():
        home = sim.directory(sim.JOBS, key)
        owner, proc = read(home / "owner.json"), read(home / "process.json")
        require(owner["session"] == run.name and row["pid"] == proc["pid"], "Wrong session or PID")
        require(read(home / "job.json") == JOB, "Capacity inputs changed")
        cfg = read(home / "inputs.json")
        require(cfg["mod"] == owner["mod"] and cfg["overlay"] == read(home / "expected.json")["overlay"]
                and digest(home / "input.ColonizationSave") == cfg["input_sha256"], "Input mismatch")
        require(Path(proc["dll"]) == MOD.parent / owner["mod"] / "Assets/CvGameCoreDLL.dll", "Wrong DLL")
        require((home / "WBQuickSave.ColonizationWBSave").is_file(), "Missing private export")
        start = JOB["start"]
        if key in previous:
            require(row["pid"] == previous[key]["pid"], "Process changed")
            start = previous[key]["last"]
        count = JOB["turns"]
        end = start + count
        require(row["last"] == end and row["turns"] == end - JOB["start"], "Skipped a round")
        events = ["init " + owner["mod"], "ready %d" % JOB["start"]]
        for base in range(JOB["start"], end, count):
            events.append("started")
            events.extend("turn %d" % turn for turn in range(base, base + count))
        # A failed later level can leave partial output after this verified prefix.
        lines = (home / "events.txt").read_text(encoding="utf-8").splitlines()
        require(lines[:len(events)] == ["%d %s" % (proc["pid"], event) for event in events],
                "Missing event or crossed job")
        folder, = (home / "TES Reports").glob("Observer-*-T%d-N%d-*" % (start, count))
        sim.verify_light(folder, JOB, start, count)
        opening, = folder.glob("TES-T%d-*-baseline.tsv" % start)
        closing, = folder.glob("Turns-T%d-*-complete-*.tsv" % end)
        if references is not None:
            economy, = folder.glob("TES-T%d-*-complete-*.tsv" % end)
            for kind, file in (("baseline", opening), ("economy", economy), ("turns", closing)):
                current = report_digest(file)
                expected = references.setdefault((start, kind), current)
                require(expected == current, "Mismatched %s in %s T%d" % (kind, key, start))
        starts.append(opening.stat().st_mtime_ns)
        finishes.append(closing.stat().st_mtime_ns)
    require(max(starts) < min(finishes), "No common observer window at level %d" % n)
    return rows, record["memory"]


def audit(run):
    result = read(run / "capacity.json")
    require(result["session"] == run.name, "Wrong capacity record")
    previous = {}
    references = {}
    for n in range(1, result["verified"] + 1):
        previous, sample = verify_level(run, n, previous, references)
        print("%2d simultaneous, %3d turns, %5d MiB available, %4d MiB largest peak" %
              (n, n * JOB["turns"], sample["free"], sample["peak"]))
    print("Matching non-clock reports for all repeated five-turn segments")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session")
    audit(sim.directory(sim.RUNS, parser.parse_args().session))
