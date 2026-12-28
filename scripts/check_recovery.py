"""Score diagnostic estimates and recovery checks after each complete schedule.

All scores refer to realized observations, never to the controller's input.
The unit of resampling is a whole trajectory, including those with no changes.
"""

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from driftlock.clock import Trim
from driftlock.replay import run
from driftlock.response import passes, response
from driftlock.scenario import REGIMES, generate
from driftlock.study import SEEDS


def path(job):
    regime, seed = job
    tape = generate(regime, seed)
    rows = []
    for policy in ("information", "value"):
        record = run(tape, policy)
        events = record["events"]
        result = {
            "regime": regime,
            "seed": seed,
            "policy": policy,
            "tape_id": record["tape_id"],
            "qualified": record["totals"]["qualified"],
            "diagnostics": 0,
            "pre_d": 0.0,
            "pre_g": 0.0,
            "post_d": 0.0,
            "post_g": 0.0,
            "checks": 0,
            "supported": 0,
            "false_support": 0,
            "first_pass": 0,
            "before_sq": 0.0,
            "after_sq": 0.0,
        }
        for i, e in enumerate(events):
            if e["kind"] == "diagnostic":
                pre = events[i - 1]["prior"]["mean"]
                post = e["posterior"]["mean"]
                d, g, _ = tape.at(e["end"])
                result["diagnostics"] += 1
                for key, mu in (("pre", pre), ("post", post)):
                    result[key + "_d"] += (mu[0] - d) ** 2
                    result[key + "_g"] += (mu[1] - g) ** 2
            elif e["kind"] == "assessment":
                work = events[i + 1]
                if work["kind"] != "work" or work["count"] < 1 or work["pulse"] != "nominal":
                    raise ValueError("No immediate short-pulse outcome for assessment")
                d, g, _ = tape.at(work["start"] + 10)
                delta, gain = Trim(*work["trim"]).residual(d, g)
                outcome = int(passes(response(tape.mismatch).metrics["nominal"](delta, gain)))
                supported = int(e["status"] == "supported")
                result["checks"] += 1
                result["first_pass"] += outcome
                result["supported"] += supported
                result["false_support"] += supported * (1 - outcome)
                for key in ("before", "after"):
                    result[key + "_sq"] += (e[key] - outcome) ** 2
        if result["checks"] != record["totals"]["corrections"]:
            raise ValueError("Recovery counts changed")
        rows.append(result)
    return rows


def summarize(rows):
    groups = []
    rng = np.random.default_rng(5021)
    weights = rng.multinomial(len(SEEDS), np.ones(len(SEEDS)) / len(SEEDS), size=4000)
    for regime in REGIMES:
        for policy in ("information", "value"):
            rr = [r for r in rows if r["regime"] == regime and r["policy"] == policy]
            if [r["seed"] for r in rr] != list(SEEDS):
                raise ValueError("Missing recovery paths")

            def col(k, group=rr):
                return np.array([r[k] for r in group], float)

            for key, denom in (
                ("pre_d", "diagnostics"),
                ("post_d", "diagnostics"),
                ("pre_g", "diagnostics"),
                ("post_g", "diagnostics"),
                ("false_support", "supported"),
                ("first_pass", "checks"),
                ("before_sq", "checks"),
                ("after_sq", "checks"),
                ("brier_change", "checks"),
            ):
                a, b = (
                    (col("after_sq") - col("before_sq") if key == "brier_change" else col(key)),
                    col(denom),
                )
                sums = weights @ b
                ok = sums > 0
                rates = (weights[ok] @ a) / sums[ok]
                if key in ("pre_d", "post_d", "pre_g", "post_g"):
                    rates = np.sqrt(rates)
                    point = float(np.sqrt(a.sum() / b.sum()))
                else:
                    point = float(a.sum() / b.sum()) if b.sum() else None
                lo, hi = np.quantile(rates, [0.025, 0.975]) if len(rates) else (None, None)
                groups.append(
                    {
                        "regime": regime,
                        "policy": policy,
                        "metric": key,
                        "events": int(b.sum()),
                        "trajectories_with_events": int(np.count_nonzero(b)),
                        "valid_replicates": int(ok.sum()),
                        "estimate": point,
                        "low": lo,
                        "high": hi,
                    }
                )
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--out", default=Path("results"), type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.jobs) as workers:
        data = [r for a in workers.map(path, [(g, s) for g in REGIMES for s in SEEDS]) for r in a]
    with (Path(__file__).resolve().parents[1] / "results" / "main_paths.csv").open() as handle:
        original = {
            (r["tape_id"], r["policy"]): int(r["qualified"]) for r in csv.DictReader(handle)
        }
    for r in data:
        if r["qualified"] != original[(r["tape_id"], r["policy"])]:
            raise ValueError("Replay disagreement during post-hoc assessment")
    for filename, rows in (("recovery_paths.csv", data), ("recovery_check.csv", summarize(data))):
        with (args.out / filename).open("w", newline="") as f:
            out = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
            out.writeheader()
            out.writerows(rows)
        print(filename, len(rows), flush=True)


if __name__ == "__main__":
    main()
