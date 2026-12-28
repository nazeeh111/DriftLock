"""Post-study demand sensitivity. The device path and shot streams are held fixed."""

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np

from driftlock.replay import run
from driftlock.scenario import generate
from driftlock.study import METRICS, estimates

POLICIES = ("nominal", "robust", "information", "gated", "value")


def one(seed):
    original = generate("gradual", seed)
    records = []
    for divisor in (1, 2, 3):
        s = original.demand
        d = replace(s, requests=tuple(x // divisor for x in s.requests))
        tape = replace(original, demand=d)
        for p in POLICIES:
            trial = run(tape, p)
            if trial["path_id"] != original.path_id:
                raise ValueError("Drift changed with demand")
            records.append(
                dict(
                    seed=seed,
                    divisor=divisor,
                    policy=p,
                    tape_id=tape.identity,
                    path_id=tape.path_id,
                    **trial["totals"],
                )
            )
    return records


def save(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    seeds = range(60001, 60033)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        records = [r for group in pool.map(one, seeds) for r in group]
    save(args.out / "load_paths.csv", records)
    diffs = []
    for divisor in (1, 2, 3):
        grouped = {
            p: [r for r in records if r["divisor"] == divisor and r["policy"] == p]
            for p in POLICIES
        }
        for p in POLICIES[:-1]:
            comparisons = list(zip(grouped["value"], grouped[p], strict=True))
            if not all(a["tape_id"] == b["tape_id"] for a, b in comparisons):
                raise ValueError("Unequal input pair")
            array = np.array([[a[m] - b[m] for m in METRICS] for a, b in comparisons])
            for estimate in estimates(array, METRICS):
                diffs.append(
                    dict(divisor=divisor, n=len(seeds), first="value", second=p, **estimate)
                )
        print(
            divisor,
            [
                round(np.mean([r["throughput"] for r in group]) / 1e6, 3)
                for group in grouped.values()
            ],
            flush=True,
        )
    save(args.out / "load_paired.csv", diffs)


if __name__ == "__main__":
    main()
