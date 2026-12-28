"""Cross-check every archived path and paired interval without using the study reducer.

Checks the serialized experiment contract, the common inputs and fork identities,
all accounting identities, and the bootstrap directly from integer resampling.
"""

import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from driftlock.scenario import generate
from driftlock.study import source_id

ROOT = Path(__file__).resolve().parents[1] / "results"


def read_csv(stem):
    with (ROOT / (stem + ".csv")).open() as f:
        return list(csv.DictReader(f))


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def equal(x, y):
    return np.isclose(float(x), float(y), rtol=5e-11, atol=1e-12)


def group(row):
    return (row["regime"], float(row["scale"]), int(row["extra_ns"]))


def audit(kind):
    manifest = json.loads((ROOT / f"{kind}_manifest.json").read_text())
    check(manifest["controller_and_analysis"] == source_id(), "Study or simulator sources changed")
    main = kind == "main"
    seeds = range(40001, 40065) if main else range(50001, 50033)
    check(list(seeds) == manifest["seeds"], "Changed seed split")
    rows = read_csv(kind + "_paths")
    check(len(rows) == (2880 if main else 4480) == manifest["rows"], "Unexpected path count")
    lookup = defaultdict(dict)
    for r in rows:
        key = group(r) + (r["policy"],)
        seed = int(r["seed"])
        check(seed not in lookup[key], "Repeated path/policy")
        lookup[key][seed] = r
        a = {
            k: int(r[k])
            for k in (
                "requested",
                "served",
                "qualified",
                "missed",
                "rejected",
                "over_error",
                "over_leakage",
                "work_ns",
                "horizon_ns",
                "idle_ns",
                "calibration_ns",
                "blocking_ns",
                "downtime_ns",
                "shots",
                "corrections",
            )
        }
        check(
            a["requested"] == a["served"] + a["missed"]
            and a["served"] == a["rejected"] + a["qualified"],
            "Unbalanced requests",
        )
        check(
            max(a["over_error"], a["over_leakage"])
            <= a["rejected"]
            <= a["over_error"] + a["over_leakage"],
            "Incorrect union of failed limits",
        )
        check(a["work_ns"] == a["served"] * (48 if r["policy"] == "robust" else 20), "Pulse cost")
        check(a["downtime_ns"] == a["calibration_ns"] + a["blocking_ns"], "Unbilled calibration")
        check(
            a["horizon_ns"] == 2_304_000 == a["work_ns"] + a["idle_ns"] + a["downtime_ns"], "Clock"
        )
        check(equal(r["throughput"], a["qualified"] / 0.002304), "Throughput denominator")
        if r["policy"] in ("nominal", "robust"):
            check(not any(a[k] for k in ("shots", "corrections", "downtime_ns")), "Static overhead")
        else:
            probes = (a["shots"] - a["corrections"] * 24) // 40
            check(a["shots"] == probes * 40 + a["corrections"] * 24, "Shot budget")
            check(
                a["blocking_ns"] == 16 * 1600 + 1200 * probes + 900 * a["corrections"],
                "Decision cost",
            )
    groups = {k[:3] for k in lookup}
    check(len(groups) == (5 if main else 35), "Missing cells")
    policies = {"nominal", "robust", "information", "value"}
    if main:
        policies.update(("correct", "hold", "gated", "periodic", "point"))
    for label, scale, wait in groups:
        key = label, scale, wait
        for s in seeds:
            tape = generate(label, s, scale, wait)
            tid = tape.identity
            for p in policies:
                row = lookup[key + (p,)][s]
                check(row["tape_id"] == tid and row["path_id"] == tape.path_id, "Pairing failure")
                check(int(row["requested"]) == sum(tape.demand.requests), "Different order books")
            if main:
                c, h = [lookup[key + (p,)][s] for p in ("correct", "hold")]
                check(
                    c["state_id"]
                    and c["state_id"] == h["state_id"]
                    and c["fork_ns"] == h["fork_ns"],
                    "Unmatched fork",
                )
                observed = c if int(c["proposed"]) else h
                check(
                    observed["qualified"] == lookup[key + ("information",)][s]["qualified"],
                    "Lost natural branch",
                )
    n = len(seeds)
    draws = np.random.default_rng(7075).multinomial(n, np.full(n, 1 / n), size=4000)
    indexes = np.array([np.repeat(np.arange(n), row) for row in draws])
    total = 0
    for mode in ("means", "paired"):
        seen = set()
        for r in read_csv(kind + "_" + mode):
            k = group(r)
            m = r["metric"]
            pp = [r["first"], r["second"]] if mode == "paired" else [r["policy"]]
            item = (*k, *pp, m)
            check(item not in seen, "Duplicate result")
            seen.add(item)
            check(int(r["n"]) == n, "Wrong sample size")
            arrays = [np.array([float(lookup[k + (p,)][s][m]) for s in seeds]) for p in pp]
            x = arrays[0] if len(pp) == 1 else arrays[0] - arrays[1]
            if len(pp) == 2:
                check(
                    sum(x > 0) == int(r["positive"]) and sum(x < 0) == int(r["negative"]),
                    "Sign counts",
                )
            a, b = np.percentile(x[indexes].mean(axis=1), [2.5, 97.5])
            check(
                equal(x.mean(), r["mean"]) and equal(a, r["low"]) and equal(b, r["high"]),
                "Interval disagreement " + str(item),
            )
            total += 1
    check(total == (1585 if main else 840), "Incomplete endpoints")
    print(kind, len(rows), "path-policy rows,", total, "point estimates and intervals verified")


if __name__ == "__main__":
    audit("main")
    audit("map")
