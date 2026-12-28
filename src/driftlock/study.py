"""Paired path experiment and reproducible percentile intervals."""

import csv
import hashlib
import itertools
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import numpy as np

from .policy import POLICIES
from .replay import run, write_json
from .response import ERROR_LIMIT, LEAK_LIMIT, TABLE, fingerprint
from .scenario import REGIMES, digest, generate

SEEDS = range(40001, 40065)
MAP_SEEDS = range(50001, 50033)
SCALES = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0)
WAITS = (0, 180, 600, 1100, 2000)
FORK_BATCH = 6
BOOT = 4000
STAT_SEED = 7075
METRICS = (
    "throughput",
    "qualified",
    "missed",
    "rejected",
    "missed_useful",
    "infidelity",
    "leakage",
    "over_error",
    "over_leakage",
    "calibration_ns",
    "downtime_ns",
    "blocking_ns",
    "idle_ns",
    "corrections",
    "shots",
)
CONTRASTS = (
    ("value", "information"),
    ("value", "nominal"),
    ("value", "gated"),
    ("value", "point"),
    ("value", "periodic"),
    ("value", "robust"),
    ("information", "nominal"),
    ("gated", "information"),
    ("periodic", "nominal"),
    ("point", "nominal"),
    ("robust", "nominal"),
    ("correct", "hold"),
)
MAP_PAIRS = (
    ("value", "nominal"),
    ("value", "robust"),
    ("information", "nominal"),
    ("value", "information"),
)


def paired_fork(tape, original):
    """Change only the selected treatment after identical evidence in batch six."""

    def prefix(r):
        i = next(
            i
            for i, e in enumerate(r["events"])
            if e["batch"] == FORK_BATCH and e["kind"] == "update"
        )
        block = r["events"][i].copy()
        applied = block.pop("applied")
        return [*r["events"][:i], block], applied

    before, action = prefix(original)
    common = {
        "state_id": digest(before),
        "fork_ns": before[-1]["end"],
        "proposed": int(action != before[-1]["trim"]),
    }
    other = "hold" if common["proposed"] else "correct"
    opposite = run(tape, "information", {FORK_BATCH: {"apply": other}})
    after, alt = prefix(opposite)
    if before != after or action == alt:
        raise ValueError("Branch mismatch or degenerate counterfactual")
    if other == "hold":
        correct, hold = original, opposite
    else:
        correct, hold = opposite, original
    if prefix(hold)[1] != before[-1]["trim"] or prefix(correct)[1] == before[-1]["trim"]:
        raise ValueError("Fork treatment labels do not match the applied trims")
    return {"correct": correct, "hold": hold}, common


def _case(job):
    kind, regime, scale, seed = job
    base = generate(regime, seed, scale)
    rows = []

    def row(tape, label, r):
        t = r["totals"]
        if t["infidelity"] is None:
            raise ValueError("Missing service for a study trajectory")
        return dict(
            regime=regime,
            seed=seed,
            scale=scale,
            extra_ns=tape.demand.extra_ns,
            path_id=tape.path_id,
            tape_id=tape.identity,
            policy=label,
            **t,
        )

    if kind == "main":
        for policy in POLICIES:
            result = run(base, policy)
            if policy == "information":
                forks, common = paired_fork(base, result)
            rows.append(row(base, policy, result))
        for label, r in forks.items():
            f = row(base, label, r)
            f.update(
                common,
                local_qualified=r["batches"][FORK_BATCH]["qualified"],
                local_missed=r["batches"][FORK_BATCH]["missed"],
            )
            rows.append(f)
    elif kind == "map":
        # Open loop has zero shots, so the additional wait cannot affect its events.
        fixed = {p: run(base, p) for p in ("nominal", "robust")}
        for wait in WAITS:
            tape = replace(base, demand=replace(base.demand, extra_ns=wait))
            for p in ("nominal", "robust", "information", "value"):
                r = fixed[p] if p in fixed else run(tape, p)
                if r["path_id"] != tape.path_id or (p in fixed and r["totals"]["shots"]):
                    raise ValueError("Mismatched path or invalid reuse")
                rows.append(row(tape, p, r))
    else:
        raise ValueError("Unknown study")
    return rows


def _one(job_args):
    folder, job, signature = job_args
    name = digest([signature, job])
    path = folder / (name + ".json") if folder else None
    if path and path.exists():
        saved = json.loads(path.read_text())
        if digest([name, saved["rows"]]) != saved["digest"]:
            raise ValueError(f"Changed checkpoint {path}")
        return saved["rows"]
    rows = _case(job)
    if path:
        write_json(path, {"digest": digest([name, rows]), "rows": rows})
    return rows


def _csv(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open("w", newline="") as f:
        writer = csv.DictWriter(f, keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


@lru_cache(maxsize=8)
def _weights(n):
    rng = np.random.default_rng(STAT_SEED)
    return rng.multinomial(n, np.ones(n) / n, size=BOOT) / n


def estimates(data, metrics):
    """One row per trajectory, with common bootstrap weights across endpoints."""
    data = np.asarray(data, dtype=float)
    if (
        data.ndim != 2
        or data.shape[0] < 2
        or data.shape[1] != len(metrics)
        or not np.isfinite(data).all()
    ):
        raise ValueError("Invalid trajectory matrix")
    point = data.mean(axis=0)
    lo, hi = np.quantile(_weights(len(data)) @ data, [0.025, 0.975], axis=0)
    for j, m in enumerate(metrics):
        yield {"metric": m, "mean": float(point[j]), "low": float(lo[j]), "high": float(hi[j])}


def summarize(rows, kind):
    """Validate pairing before differencing. Refuse duplicates and missing policies."""
    raw, comp = [], []
    for key, group in itertools.groupby(sorted(rows, key=_group), key=_group):
        regime, scale, wait = key
        policies = {}
        for row in group:
            d = policies.setdefault(row["policy"], {})
            if row["seed"] in d:
                raise ValueError("Duplicate trajectory within policy")
            d[row["seed"]] = row
        expected = set(
            (*POLICIES, "correct", "hold")
            if kind == "main"
            else ("nominal", "robust", "information", "value")
        )
        if set(policies) != expected:
            raise ValueError("Missing or extra policies")
        seeds = sorted(policies["nominal"])
        ids = {seed: policies["nominal"][seed]["tape_id"] for seed in seeds}
        info = {"regime": regime, "scale": scale, "extra_ns": wait, "n": len(seeds)}
        metrics = METRICS if kind == "main" else ("throughput", "missed", "downtime_ns")
        arrays = {}
        for p in sorted(policies):
            entries = policies[p]
            if {s: r["tape_id"] for s, r in entries.items()} != ids:
                raise ValueError("Unequal trajectories")
            arrays[p] = np.array([[entries[s][m] for m in metrics] for s in seeds], float)
            raw.extend(dict(**info, policy=p, **x) for x in estimates(arrays[p], metrics))
        for a, b in CONTRASTS if kind == "main" else MAP_PAIRS:
            diff = arrays[a] - arrays[b]
            use = metrics
            if a == "correct":
                if any(policies[a][s]["state_id"] != policies[b][s]["state_id"] for s in seeds):
                    raise ValueError("Unequal counterfactual states")
                local = ("local_qualified", "local_missed")
                diff = np.column_stack(
                    (diff, [[policies[a][s][m] - policies[b][s][m] for m in local] for s in seeds])
                )
                use = metrics + local
            for j, x in enumerate(estimates(diff, use)):
                comp.append(
                    dict(
                        **info,
                        first=a,
                        second=b,
                        **x,
                        positive=int((diff[:, j] > 0).sum()),
                        negative=int((diff[:, j] < 0).sum()),
                    )
                )
    return raw, comp


def _group(row):
    return row["regime"], float(row["scale"]), int(row["extra_ns"])


def source_id():
    h = hashlib.sha256(TABLE.read_bytes())
    for name in (
        "scenario",
        "clock",
        "pulses",
        "physics",
        "response",
        "inference",
        "policy",
        "schedule",
        "replay",
        "reuse",
        "study",
    ):
        h.update(Path(__file__).with_name(name + ".py").read_bytes())
    return h.hexdigest()


def study(folder, kind="main", count=None, jobs=1, cache=None):
    if kind not in ("main", "map") or not 1 <= jobs <= 12:
        raise ValueError("Expected main or map, and 1..12 workers")
    pool = SEEDS if kind == "main" else MAP_SEEDS
    if count is not None and not 2 <= count <= len(pool):
        raise ValueError(f"Expected 2 to {len(pool)} seeds")
    seeds = pool[:count]
    signature = source_id()
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    if cache:
        cache = Path(cache)
        cache.mkdir(exist_ok=True, parents=True)
    cases = [
        (cache, (kind, regime, scale, s), signature)
        for s in seeds
        for regime in (REGIMES if kind == "main" else ("gradual",))
        for scale in ((1.0,) if kind == "main" else SCALES)
    ]
    rows = []

    def collect(iterator):
        for i, group in enumerate(iterator, 1):
            rows.extend(group)
            if i % 10 == 0 or i == len(cases) or i == 1:
                print(f"{kind} {i}/{len(cases)} path cases", flush=True)

    if jobs == 1:
        collect(map(_one, cases))
    else:
        with ProcessPoolExecutor(max_workers=jobs) as workers:
            collect(workers.map(_one, cases))
    if source_id() != signature:
        raise RuntimeError("Simulator changed during study")
    raw, paired = summarize(rows, kind)
    _csv(folder / (kind + "_paths.csv"), rows)
    _csv(folder / (kind + "_means.csv"), raw)
    _csv(folder / (kind + "_paired.csv"), paired)
    write_json(
        folder / (kind + "_manifest.json"),
        {
            "study": kind,
            "controller_and_analysis": signature,
            "model": fingerprint(),
            "seeds": list(seeds),
            "regimes": list(REGIMES) if kind == "main" else ["gradual"],
            "error": ERROR_LIMIT,
            "leakage": LEAK_LIMIT,
            "bootstrap": BOOT,
            "resample_seed": STAT_SEED,
            "paths": len(cases),
            "rows": len(rows),
            "units": "ns, probabilities, gates and gates per second",
            "fork_batch": FORK_BATCH if kind == "main" else None,
            "scales": list(SCALES) if kind == "map" else [1.0],
            "waits": list(WAITS) if kind == "map" else [180],
        },
    )
