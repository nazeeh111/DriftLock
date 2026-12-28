"""Supplemental sensitivity checks after the main analysis was frozen.

1. Repeat closed-loop operation with a four-level plant and unchanged controller.
2. Vary only the anharmonicity to test whether leakage independently rejects
   gates at the same error and leakage limits. This is not a new benchmark regime.
"""

import argparse
import csv
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from driftlock.clock import RESET, shot_ns
from driftlock.physics import MISMATCH, PROBES, STANDARD, channel, channel_metrics
from driftlock.replay import run, score
from driftlock.response import ERROR_LIMIT, LEAK_LIMIT, Response, build_tables
from driftlock.scenario import generate
from driftlock.schedule import schedule

ALPHAS = range(-250, -199, 10)
POLICIES = ("nominal", "robust", "information", "value")
REGIMES = ("gradual", "mismatch")
SEEDS = range(40001, 40009)


def reader(tape, plant):
    """Independently address the same uniforms at actual, possibly changed shot times."""

    def sample(batch, t, trim, q, role, index, n):
        root = [tape.seed, batch, int(role == "check"), tuple(PROBES).index(q), index]
        u = np.random.default_rng(root).uniform(size=n)
        mid = t + RESET + PROBES[q] / 2 + np.arange(n) * shot_ns(q, tape.demand)
        d, g, bias = tape.at(mid)
        freq, amp = trim.residual(d, g)
        return int(np.count_nonzero(u < plant.probability(q, freq, amp, bias)))

    return sample


def closed_loop(path):
    plant = [Response(i, path) for i in (False, True)]
    for r in REGIMES:
        for s in SEEDS:
            tape = generate(r, s)
            device = plant[tape.mismatch]
            for p in POLICIES:
                record = run(tape, p)
                old = record["totals"]
                events = schedule(tape.demand, p, reader(tape, device))
                new = score(tape, events, surfaces=device)["totals"]

                def actions(trace):
                    return [
                        (e["kind"], e["start"], e["end"], e["trim"], e.get("probe")) for e in trace
                    ]

                yield {
                    "regime": r,
                    "seed": s,
                    "policy": p,
                    "changed": int(actions(events) != actions(record["events"])),
                    "old": old["qualified"],
                    "new": new["qualified"],
                    "missed": new["missed"],
                    "rejected": new["rejected"],
                    "leakage_only": new["rejected"] - new["over_error"],
                    "error": new["infidelity"],
                    "leakage": new["leakage"],
                    "delta": new["throughput"] - old["throughput"],
                }


def limits():
    d, g = np.meshgrid([-1.15, 0, 1.15], [0.935, 1.0, 1.065])
    d, g = d.ravel(), g.ravel()
    for alpha in ALPHAS:
        for levels in (3, 4, 5):
            device = replace(STANDARD, alpha_mhz=alpha, levels=levels)
            for pulse in ("nominal", "robust"):
                scores = channel_metrics(channel(pulse, d, g, device, 0.0625))
                for delta, gain, (error, leak) in zip(d, g, scores, strict=True):
                    yield {
                        "alpha": alpha,
                        "levels": levels,
                        "pulse": pulse,
                        "detuning": delta,
                        "gain": gain,
                        "infidelity": error,
                        "leakage": leak,
                        "leakage_only": int(error <= ERROR_LIMIT and leak > LEAK_LIMIT),
                    }


def write(path, rows):
    rows = list(rows)
    with path.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(
        path,
        len(rows),
        "rows,",
        sum(r["leakage_only"] for r in rows),
        "leakage-only failures",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument(
        "--grid", type=Path, help="reuse the level-4 grid from validation --rescore --scratch"
    )
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    if args.grid:
        write(args.out / "four_level.csv", closed_loop(args.grid))
    else:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "plant.npz"
            build_tables(
                path, dt=0.0625, n=21, devices=[replace(d, levels=4) for d in (STANDARD, MISMATCH)]
            )
            write(args.out / "four_level.csv", closed_loop(path))
    write(args.out / "leakage_stress.csv", limits())


if __name__ == "__main__":
    main()
