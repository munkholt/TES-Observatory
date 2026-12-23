"""Collect paired 20-turn New Sweden benchmarks, skipping incomplete attempts."""
import argparse
from collections import Counter
import csv
from io import StringIO
from pathlib import Path
import re
from statistics import median
import sys

import observer

CONTROL = "Control-P-223ca00c"
LIGHT = "Light-P-0c98ef30"
SEEDS = (421, 1492, 1701)
# Original owner, city ID, coordinates, founding turn. IDs repeat across nations.
FORT = {209: (0, "8192", "40", "32", "3"), 165: (0, "8192", "40", "55", "1")}
QUEBEC = (12, "8192", "28", "51", "7")
COLUMNS = (
    "ms", "median_ms", "p95_ms", "worst_ms", "requests", "searches", "failed", "candidates", "scored",
    "ai_population", "ai_active", "ai_value", "ai_food_checks", "ai_shortages", "ai_missing", "ai_waste",
    "sw_population", "sw_active", "sw_value", "sw_food_checks", "sw_shortages", "sw_missing", "sw_waste",
    "quebec_windows", "quebec_missing", "fort_windows", "fruit_valued", "fruit_loaded", "fruit_arrived",
    "fruit_used", "fruit_forced", "fruit_stock", "fruit_gap", "fruit_inbound",
    "brandy_made", "brandy_market", "brandy_forced"
)


def endpoints(folder, first, label, notes):
    """Report transfers and use separately. Never fill in missing city histories."""
    totals = Counter()
    prior = None
    incident = False
    for report in sorted(folder.glob("TES-T*.tsv"), key=lambda p: int(p.name.split("-")[1][1:])):
        current = None
        with report.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                if row["kind"] not in ("city", "yield"):
                    continue
                key = (int(row["owner"]), row["city_id"], row["x"], row["y"], row["founded"])
                if first == 209 and key == QUEBEC and row["kind"] == "city":
                    current = row
                    if int(row["end"]) == first:
                        continue
                    totals["quebec_windows"] += 1
                    totals["quebec_missing"] += int(row["food_missing"] or 0)
                    if row["food_first_short"] and not incident:
                        incident = True
                        print(label, "Quebec first shortage T" + row["food_first_short"], file=notes)
                        if prior:
                            print(f"  T{prior['end']} stock {prior['food']}, forecast {prior['food_net']}", file=notes)
                        if row.get("short_stock"):
                            balance = int(row["short_stock"]) + int(row["short_growth_net"])
                            if balance >= 0:
                                raise ValueError("Nonnegative first shortage balance")
                            print(f"  population {row['short_pop']}, production pass {row['short_yield_net']}, "
                                  f"pre-growth stock {row['short_stock']}, growth change {row['short_growth_net']}, "
                                  f"balance {balance}, transfers in/out {row['short_in']}/{row['short_out']}", file=notes)
                if key != FORT[first] or int(row["end"]) == first:
                    continue
                if row["kind"] == "city":
                    totals["fort_windows"] += 1
                elif row["code"] == "YIELD_FRUITS":
                    totals["fruit_windows"] += 1
                    if int(row["end"]) == first + 20:
                        for field in ("stock", "gap", "inbound"):
                            totals["fruit_" + field] = int(row[field] or 0)
                    for k, field in (("arrived", "arrivals"), ("used", "consumed"), ("forced", "forced_sale")):
                        totals["fruit_" + k] += int(row[field] or 0)
                elif row["code"] == "YIELD_HOOCH":
                    totals["brandy_windows"] += 1
                    for k, field in (("made", "produced"), ("market", "market"), ("forced", "forced_sale")):
                        totals["brandy_" + k] += int(row[field] or 0)
        prior = current
    if totals["fruit_windows"] != totals["fort_windows"] or totals["brandy_windows"] != totals["fort_windows"]:
        raise ValueError(f"{label} needs all fruit and brandy records at Fort Christina")
    return totals


def collect(folder, first):
    if not any(folder.glob("TES-T*-complete-*ms.tsv")):
        return None
    baseline, reports, description = run = observer.read_run(folder)
    if " complete " not in description:
        return None
    if set(reports) != {(t, t + 5) for t in range(first, first + 20, 5)}:
        raise ValueError(f"{folder.name} needs all four windows")
    if baseline[:2] != (0, first) or not any(r[1] == "city" and r[2] == FORT[first] for r in baseline[2]):
        raise ValueError(f"{folder.name} does not match the New Sweden opening")
    details = observer.read_turns(folder, reports)
    if any(v["town"] != int(FORT[first][1]) for v in details[0].values()):
        raise ValueError(f"{folder.name} needs Fort Christina selected for tracing")
    return folder, run, details


def summarize_group(group, first, build, notes):
    folder, run, (turns, freight) = group[0]
    for other in group[1:]:
        observer.check_repeat([folder, other[0]], [run, other[1]], [group[0][2], other[2]], StringIO())
    # One observation per seed. Repeats only refine wall time estimates.
    totals = endpoints(folder, first, build, notes)
    clocks = []
    for _, _, (rows, _) in group:
        durations = sorted(r["ms"] for r in rows.values())
        clocks.append((sum(durations), median(durations), durations[18], durations[-1]))
    for key, times in zip(COLUMNS[:4], zip(*clocks)):
        totals[key] = median(times)
    for r in turns.values():
        for key in ("requests", "searches", "failed", "candidates", "scored"):
            totals[key] += r[key]
    for (_, good), r in freight.items():
        if good == "YIELD_FRUITS":
            totals["fruit_valued"] += r["valued"]
            totals["fruit_loaded"] += r["loaded"]
    for (_, end), (_, (owners, _)) in run[1].items():
        for owner, row in owners.items():
            side = "sw_" if owner == 0 else "ai_"
            if end == first + 20:
                for key in ("population", "active", "value"):
                    totals[side + key] += row[key]
            for key in ("food_checks", "shortages", "missing", "waste"):
                field = "food_" + key if key in ("shortages", "missing") else key
                totals[side + key] += row[field]
    return totals


def batch(root, output, notes, builds=(CONTROL, LIGHT), starts=(209, 165), seeds=SEEDS):
    if not root.is_dir() or builds[0] == builds[1] or any(not re.fullmatch(r"[a-zA-Z0-9-]+", b) for b in builds):
        raise ValueError("Select a reports directory and two different build labels")
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(("opening", "seed", "status", "variant", "replays") + COLUMNS)
    complete = True
    for first in starts:
        opening = None
        repeated = False
        for seed in seeds:
            print(f"T{first} seed {seed}", file=notes)
            groups = []
            for build in builds:
                group = []
                for folder in sorted(root.glob(f"Observer-{build}-S{seed}-P0-T{first}-N20-*")):
                    if not folder.is_dir():
                        continue
                    item = collect(folder, first)
                    if item is None:
                        print("  skipped unfinished", folder.name, file=notes)
                        continue
                    if opening is None:
                        opening = item[1][0]
                    if item[1][0] != opening:
                        raise ValueError(f"Opening colonies, stocks, population or fleet changed in {folder.name}")
                    group.append(item)
                groups.append(group)
            counts = [len(g) for g in groups]
            print(f"  {builds[0]} x{counts[0]}, {builds[1]} x{counts[1]}", file=notes)
            values = [summarize_group(g, first, b, notes) if g else None for b, g in zip(builds, groups)]
            if seed == 421:
                repeated = min(counts) >= 2
            if not min(counts) or not repeated:
                complete = False
            if not min(counts):
                continue
            status = "paired" if repeated else "provisional"
            rows = []
            for name, count, v in zip(builds, counts, values):
                cells = ["" if (k == "quebec_missing" and v["quebec_windows"] != 4) or
                         (k.startswith(("fruit_", "brandy_")) and v["fort_windows"] != 4)
                         else v[k] for k in COLUMNS]
                rows.append(cells)
                writer.writerow([first, seed, status, name, count] + cells)
            delta = [b - a if a != "" and b != "" else "" for a, b in zip(*rows)]
            writer.writerow([first, seed, status, "Light-Control", ""] + delta)
            # Divergence across versions is expected. RNG state is a marker, not a cause.
            left, right = (g[0][2][0] for g in groups)
            changed = next((t for t in sorted(left) if left[t]["rng_end"] != right[t]["rng_end"]), None)
            print("  First differing end-of-turn gameplay RNG", changed or "none", file=notes)
    return complete


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reports", type=Path, nargs="?", default=Path.home() / "TES Reports")
    cli.add_argument("--control", default=CONTROL)
    cli.add_argument("--light", default=LIGHT)
    cli.add_argument("--turn", type=int, choices=sorted(FORT))
    args = cli.parse_args()
    try:
        # Validate all pairs before writing any table, even when redirected.
        table = StringIO()
        ready = batch(args.reports, table, sys.stderr, (args.control, args.light),
                      (args.turn,) if args.turn else (209, 165))
        sys.stdout.write(table.getvalue())
        if not ready:
            print("Pending. Each opening needs two runs per build on 421 and one on 1492 and 1701.", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        cli.error(str(error))
