"""Summarize a local TES observer run or compare two from the same opening save."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import re
from itertools import zip_longest
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cloudflare"))
from client.food import check_food, FIELDS

# Positions are snapshots. Flows and sampled work cover just the stated interval.
CITY = ("population", "active", "value", "food_checks", "food_shortages", "food_missing")
GOODS = ("waste", "market_gold", "route_dispatch",)
FLEET = ("staff_us", "route_us")
COLUMNS = ("towns",) + CITY + GOODS + FLEET


STOCK_CODES = frozenset(json.loads((Path(__file__).resolve().parents[1] /
    "cloudflare/schema.json").read_text(encoding="utf-8"))["yields"])


def read_report(path, baseline):
    by_owner = defaultdict(Counter)
    nations = {}
    opening = []
    cities = set()
    detail_keys = set()
    goods = defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, delimiter="\t")
        headers = rows.fieldnames or []
        required = {"kind","scope","turn","start","end","owner","city_id","x","y","founded",
                    "nation","code","stock","seats","filled",*CITY,*GOODS,*FLEET,*FIELDS}
        if len(set(headers)) != len(headers) or not required.issubset(headers):
            raise ValueError(f"Missing or duplicate columns in {path.name}")
        meta = next(rows, None)
        if not meta or None in meta or None in meta.values() or meta["kind"] != "report" or meta["scope"] != "all":
            raise ValueError(f"{path.name} needs an all-nations report")
        start, end = int(meta["start"]), int(meta["end"])
        if int(meta["turn"]) != end:
            raise ValueError(f"Stale sample in {path.name}")
        for row in rows:
            if None in row or None in row.values() or any(
                row[k] != meta[k] for k in ("scope", "turn", "start", "end")
            ):
                raise ValueError(f"Inconsistent rows in {path.name}")
            kind, owner = row["kind"], int(row["owner"])
            if kind not in {"city","yield","fleet","facility","expert"}:
                raise ValueError(f"Unexpected row in {path.name}")
            if kind != "fleet":
                key = (owner, row["city_id"], row["x"], row["y"], row["founded"])
                if not all(key[1:]):
                    raise ValueError(f"Missing city identity in {path.name}")
                if kind != "city":
                    detail_keys.add(key)
            if kind == "fleet":
                if owner in nations:
                    raise ValueError(f"Repeated nation in {path.name}")
                nations[owner] = row["nation"]
                fields = FLEET
                if baseline:
                    opening.append((owner, kind, row["nation"], row["seats"], row["filled"]))
            elif kind in ("city", "yield"):
                if kind == "city":
                    if key in cities:
                        raise ValueError(f"Repeated city in {path.name}")
                    check_food(row)
                    cities.add(key)
                    by_owner[owner]["towns"] += 1
                    fields = CITY
                    if baseline:
                        opening.append((owner, kind, key, row["population"]))
                else:
                    if row["code"] in goods[key]:
                        raise ValueError(f"Repeated yield in {path.name}")
                    goods[key].add(row["code"])
                    fields = GOODS
                    if baseline:
                        opening.append((owner, kind, key, row["code"], row["stock"]))
            else:
                continue
            for field in fields:
                if row[field] != "":
                    by_owner[owner][field] += int(row[field])
    if not cities or detail_keys != cities or any(goods[key] != STOCK_CODES for key in cities):
        raise ValueError(f"Empty, orphaned or incomplete city records in {path.name}")
    if set(nations) != {key[0] for key in cities} or set(nations) != set(by_owner):
        raise ValueError(f"Incomplete nation or city data in {path.name}")
    return (start, end), (by_owner, nations), sorted(opening)


def read_run(folder):
    label = re.fullmatch(r"Observer-(.+)-P(\d+)-T(\d+)-N(\d+)-\d{8}-\d{6}-\d+", folder.name)
    if not label:
        raise ValueError(f"Select the original Observer folder under TES Reports: {folder}")
    build, player, first, turns = label.groups()
    first, turns = int(first), int(turns)
    baseline, reports = None, {}
    for path in folder.glob("TES-T*.tsv"):
        match = re.search(r"-(baseline|interval|complete|stopped|victory|eliminated)(?:-(\d+)ms)?$", path.stem)
        if not match:
            raise ValueError(f"Unrecognized observer file {path.name}")
        kind, ms = match.groups()
        key, data, opening = read_report(path, kind == "baseline")
        if kind == "baseline":
            if baseline is not None or key != (first, first):
                raise ValueError("Unexpected baseline")
            baseline = (int(player), first, opening)
        elif key in reports:
            raise ValueError(f"Duplicate interval {key}")
        else:
            reports[key] = kind, int(ms), data
    if baseline is None:
        raise ValueError(f"Missing baseline in {folder}")
    last, state = first, "baseline"
    comparable = {}
    for (start, end), (kind, ms, data) in sorted(reports.items()):
        if (state not in ("baseline", "interval") or last != start or end > first + turns or
                not 0 <= end - start <= 5 or (kind == "interval" and end - start != 5) or
                (kind == "complete" and end != first + turns)):
            raise ValueError(f"Broken observer sequence at {start}-{end}")
        last, state = end, kind
        # A victory or elimination can interrupt a round between player turns.
        if kind not in ("eliminated", "victory") and end > start:
            comparable[start, end] = ms, data
    if state in ("baseline", "interval"):
        state = "incomplete"
    return baseline, comparable, f"{build} P{player} T{first}-{last} {state} ({turns} requested)"


def seed_for(folder):
    match = re.search(r"-S(\d+)-P\d+-T\d+-N\d+-", folder.name)
    return int(match[1]) if match else None  # Light O had no preset.


def read_turns(folder, intervals):
    """Check clock and path totals before quoting the slowest turn."""
    if seed_for(folder) is None:
        return {}, {}
    turns, freight = {}, {}
    for path in folder.glob("Turns-T*.tsv"):
        if not re.search(r"-(?:interval|complete|stopped)-\d+ms$", path.stem):
            continue  # Discard partial terminal rounds.
        end = int(path.name.split("-")[1][1:])
        if not any(stop == end for _, stop in intervals):
            raise ValueError(f"Unpaired observer turn log {path.name}")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                if None in row or None in row.values():
                    raise ValueError(f"Malformed turn log {path.name}")
                t, good = int(row["end"]), row["good"]
                values = {k: int(v) for k, v in row.items() if k != "good" and v}
                if good:
                    if t not in turns or (t, good) in freight or turns[t]["town"] != values["town"]:
                        raise ValueError(f"Unexpected freight row at T{t}")
                    reasons = ("busy", "protected", "full", "inbound", "crowded", "no_path", "no_room", "valued")
                    if sum(values[k] for k in reasons) != values["accepted"]:
                        raise ValueError(f"Unaccounted pickups at T{t}")
                    freight[t, good] = values
                else:
                    if (t in turns or values["ms"] < 0 or not values["failed"] <= values["searches"] <= values["requests"]
                            or not values["scored"] <= values["eligible"] <= values["candidates"]):
                        raise ValueError(f"Inconsistent turn counters at T{t}")
                    turns[t] = values
    expected = [t for a, b in sorted(intervals) for t in range(a + 1, b + 1)]
    if sorted(turns) != expected:
        raise ValueError("Missing or unexpected turn measurements")
    for (a, b), (ms, _) in intervals.items():
        if sum(turns[t]["ms"] for t in range(a + 1, b + 1)) != ms:
            raise ValueError(f"Turn times do not add up at T{a}-{b}")
    for t in expected:
        prior = turns[t-1]["rng_end"] if t-1 in turns else seed_for(folder)
        if (t-1 in turns or prior) and turns[t]["rng_start"] != prior:
            raise ValueError(f"Unexpected gameplay seed at T{t}")
    return turns, freight


def describe_turns(name, turns, freight, good, notes):
    if not turns:
        if good:
            raise ValueError("A freight trace needs an observer run with turn details")
        return
    times = sorted(r["ms"] for r in turns.values())
    worst = max(sorted(turns), key=lambda t: turns[t]["ms"])
    sums = Counter()
    for r in turns.values():
        sums.update(r)
    print(f"{name} median {median(times):g} ms, p95 {times[(95*len(times)-1)//100]} ms, "
          f"slowest T{worst} {times[-1]} ms, {sums['calls']} freight calls, "
          f"{sums['scored']}/{sums['candidates']} route candidates scored, "
          f"{sums['requests']} path requests, {sums['searches']} searches, {sums['failed']} failed", file=notes)
    if not good:
        return
    code = good.upper().removeprefix("YIELD_")
    for t, r in sorted(turns.items()):
        if r["town"] < 0:
            raise ValueError("No town selected for this run")
        row = freight.get((t, "YIELD_" + code), freight.get((t, good), {}))
        counts = " ".join(f"{k}={v}" for k, v in row.items() if k not in ("town", "end") and v)
        if not counts:
            counts = "no matching route seen" if r["own_calls"] else "no planner calls for this nation"
        print(f"{name} T{t} town {r['town']} {good} empty calls {r['own_empty']}/{r['own_calls']} {counts}", file=notes)


def outcomes(folder):
    # Compare every exported non-clock field, including city, job and goods rows.
    files = sorted(folder.glob("TES-T*.tsv"), key=lambda p: int(p.name.split("-")[1][1:]))
    for path in files:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                yield {k: v for k, v in row.items() if not k.endswith("_us")}


def check_repeat(folders, runs, details, notes):
    if (len(runs) != 2 or not seed_for(folders[0]) or runs[0][2] != runs[1][2]
            or " complete " not in runs[0][2] or runs[0][1].keys() != runs[1][1].keys()
            or folders[0].samefile(folders[1])):
        raise ValueError("Repeat verification needs two distinct complete runs with the same build, preset and length")
    turns, other = (pair[0] for pair in details)
    for t in sorted(turns):
        if turns[t].keys() != other[t].keys():
            raise ValueError(f"Different turn fields at T{t}")
        for k, value in turns[t].items():
            if k != "ms" and value != other[t].get(k):
                raise ValueError(f"Repeat diverged by T{t} in {k}: {value} vs {other[t][k]}")
    if details[0][1] != details[1][1]:
        raise ValueError("Repeat freight traces differ")
    for left, right in zip_longest(*(outcomes(folder) for folder in folders)):
        if left != right:
            if not left or not right:
                raise ValueError("Repeat report lengths differ")
            key = next(k for k in sorted(left.keys() | right.keys()) if left.get(k) != right.get(k))
            raise ValueError(f"Repeat report differs by T{left['turn']} in {left['kind']} {key}")
    print("Repeat matched all exported non-timing fields and gameplay RNG checkpoints.", file=notes)


def summarize(folders, output, notes, verify=False, good=None):
    runs = [read_run(folder) for folder in folders]
    for name, (baseline, _, description) in zip("AB", runs):
        print(name, description, file=notes)
        if baseline != runs[0][0]:
            raise ValueError("Opening player, turn, colonies, population, stocks or fleet differ")
    if len({seed_for(folder) or 0 for folder in folders}) > 1:
        raise ValueError("Observer seed presets differ")
    details = [read_turns(folder, run[1]) for folder, run in zip(folders, runs)]
    timing = len(runs) == 1
    if verify or (len(runs) == 2 and runs[0][2] == runs[1][2] and seed_for(folders[0])):
        try:
            check_repeat(folders, runs, details, notes)
            timing = True
        except ValueError as exc:
            warning = f"{exc}. No parity or timing conclusion."
            if verify:
                raise ValueError(warning) from exc
            print("Descriptive comparison only.", warning, file=notes)
    elif not timing:
        print("Different or uncontrolled runs. No parity or timing conclusion.", file=notes)
    if timing:
        for name, (turns, freight) in zip("AB", details):
            describe_turns(name, turns, freight, good, notes)
    windows = set.intersection(*(set(run[1]) for run in runs))
    if not windows:
        raise ValueError("No matching completed intervals")
    if any(len(r[1]) != len(windows) for r in runs):
        print("Only matching intervals are included.", file=notes)
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(("start", "end", "run", "player", "nation") + COLUMNS)
    for start, end in sorted(windows):
        data = [run[1][start, end] for run in runs]
        if timing:
            print(f"T{start}-{end}", *(f"{name} {item[0]} ms" for name, item in zip("AB", data)), file=notes)
        owners = sorted(set.union(*(set(item[1][0]) for item in data)))
        for owner in owners:
            values = []
            for name, (_, (totals, nations)) in zip("AB", data):
                row = ["" if not timing and k.endswith("_us") else totals.get(owner, {}).get(k, "") for k in COLUMNS]
                values.append(row)
                writer.writerow([start, end, name, owner, nations.get(owner, "(absent)")] + row)
            if len(values) == 2:
                diff = [b - a if a != "" and b != "" else "" for a, b in zip(*values)]
                writer.writerow([start, end, "B-A", owner, ""] + diff)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path, nargs="?")
    parser.add_argument("--verify-repeat", action="store_true", help="Require a complete same-build fixed-seed repeat")
    parser.add_argument("--good", help="Print the watched town's pickup evidence, e.g. FRUITS")
    args = parser.parse_args()
    try:
        summarize([p for p in (args.first, args.second) if p], sys.stdout, sys.stderr, args.verify_repeat, args.good)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        parser.error(str(error))
