"""Blind scheduling followed by a separate truth-aware scoring pass."""

import json
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .clock import (
    CHECKS,
    OBSERVE,
    PROGRAM,
    READOUT,
    RESET,
    ROUTE,
    SETTLE,
    TURN,
    UPDATE,
    Trim,
    shot_ns,
)
from .physics import PROBES
from .pulses import DURATION
from .response import ERROR_LIMIT, LEAK_LIMIT, passes, response
from .scenario import Tape
from .schedule import schedule


def observer(tape, *, plant=None):
    """A matched exogenous uniform for each (seed, boundary, role, probe, index, shot).

    Query order and extra diagnostics in a different batch cannot move this stream.
    """
    spec = tape.demand
    if plant is None:
        plant = response(tape.mismatch)

    def observe(batch, start, trim, probe, role, index, n):
        times = start + shot_ns(probe, spec) * np.arange(n) + RESET + PROBES[probe] / 2
        d, g, bias = tape.at(times)
        delta, gain = trim.residual(d, g)
        prob = plant.probability(probe, delta, gain, bias)
        rng = np.random.default_rng(
            [tape.seed, batch, int(role == "check"), list(PROBES).index(probe), index]
        )
        return int(np.sum(rng.random(n) < prob))

    return observe


def _require(ok, msg):
    if not ok:
        raise ValueError(msg)


def audit(spec, events):
    """Reconcile from primitive charges, checking intervals and the NCO at every edge."""
    t, phase, trim = 0, 0, Trim()
    totals = defaultdict(int)
    grouped = [[] for _ in spec.requests]
    costs = {
        "decision": ROUTE,
        "update": UPDATE,
        "program": PROGRAM,
        "settle": SETTLE,
        "assessment": OBSERVE,
    }
    for e in events:
        b, kind = e["batch"], e["kind"]
        _require(0 <= b < len(grouped), "Invalid batch")
        grouped[b].append(e)
        _require(
            e["start"] == t
            and t <= e["end"]
            and b * spec.batch_ns <= t
            and e["end"] <= (b + 1) * spec.batch_ns,
            "Clock gap, overlap or late service",
        )
        length = e["end"] - t
        _require(
            e["trim"] == [trim.f, trim.a]
            and e["phase"] == phase
            and (e["intercept"] + 7 * trim.f * t) % TURN == phase,
            "Discontinuous phase or trim",
        )
        phase = (phase + 7 * trim.f * length) % TURN
        _require(phase == e["phase_end"], "Invalid phase integral")
        if kind in costs:
            _require(length == costs[kind], "Incorrect blocking charge")
            if kind == "program":
                target = Trim(*e["to"])
                _require(target != trim and trim.reachable(target), "Infeasible control")
                trim = target
        elif kind in ("check", "diagnostic"):
            n = spec.shots if kind == "diagnostic" else spec.check_shots
            ns = (RESET, PROBES[e["probe"]], READOUT, spec.extra_ns)
            fields = ("reset_ns", "pulse_ns", "readout_ns", "wait_ns")
            _require(
                n == e["shots"]
                and 0 <= e["bright"] <= n
                and length == n * sum(ns)
                and tuple(e[k] for k in fields) == ns,
                "Bad shot block",
            )
            for key, amount in zip(fields, ns):
                totals[key] += n * amount
            totals[kind + "_shots"] += n
        elif kind == "work":
            _require(
                spec.requests[b] == e["requested"]
                and 0 <= e["count"] <= e["requested"]
                and length == e["count"] * DURATION[e["pulse"]],
                "Demand or work mismatch",
            )
        elif kind != "idle":
            raise ValueError("Unknown clock entry")
        totals[kind] += length
        t = e["end"]
    _require(t == spec.horizon, "Incomplete time accounting")
    for b, row in enumerate(grouped):
        kinds = [e["kind"] for e in row]
        _require(kinds.count("work") == 1, "Missing or duplicated service")
        order = []
        if "decision" in kinds:
            order.append("decision")
            diags = [e["probe"] for e in row if e["kind"] == "diagnostic"]
            _require(row[0].get("probes") == diags, "Unplanned diagnostics")
            order.extend(["diagnostic", "update"] * len(diags))
            if "program" in kinds:
                _require(
                    diags and [e["probe"] for e in row if e["kind"] == "check"] == list(CHECKS),
                    "A control requires fresh evidence and a recovery check",
                )
                order.extend(["program", "settle", "check", "check", "assessment"])
        order.append("work")
        if "idle" in kinds:
            order.append("idle")
        _require(order == kinds, "Protocol steps out of order")
        work = row[kinds.index("work")]
        capacity = ((b + 1) * spec.batch_ns - work["start"]) // DURATION[work["pulse"]]
        _require(work["count"] == min(capacity, work["requested"]), "Work was avoidably skipped")
    return totals


def score(tape, events, *, surfaces=None):
    """Evaluate the channel of every served request at its own gate midpoint."""
    spec = tape.demand
    spent = audit(spec, events)
    plant = response(tape.mismatch) if surfaces is None else surfaces
    rows = []
    error_sum = leak_sum = 0.0
    for e in events:
        if e["kind"] != "work":
            continue
        count, pulse = e["count"], e["pulse"]
        if count:
            midpoints = e["start"] + (np.arange(count) + 0.5) * DURATION[pulse]
            det, gain, _ = tape.at(midpoints)
            metrics = plant.metrics[pulse](*Trim(*e["trim"]).residual(det, gain))
            accepted = int(passes(metrics).sum())
            err, leak = map(float, metrics.mean(axis=0))
            error_sum += err * count
            leak_sum += leak * count
            leaky = int((metrics[:, 1] > LEAK_LIMIT).sum())
            inaccurate = int((metrics[:, 0] > ERROR_LIMIT).sum())
        else:
            accepted = leaky = inaccurate = 0
            err = leak = None
        rows.append(
            {
                "batch": e["batch"],
                "requested": e["requested"],
                "served": count,
                "missed": e["requested"] - count,
                "rejected": count - accepted,
                "qualified": accepted,
                "infidelity": err,
                "leakage": leak,
                "over_leakage": leaky,
                "over_error": inaccurate,
            }
        )
    sums = {
        key: sum(r[key] for r in rows)
        for key in (
            "requested",
            "served",
            "missed",
            "rejected",
            "qualified",
            "over_leakage",
            "over_error",
        )
    }
    n = sums["served"]
    calibration = spent["check"] + spent["diagnostic"] + spent["settle"] + spent["program"]
    blocking = spent["decision"] + spent["update"] + spent["assessment"]
    unavailable = calibration + blocking
    _require(unavailable + spent["idle"] + spent["work"] == spec.horizon, "Lost device time")
    totals = dict(
        **sums,
        horizon_ns=spec.horizon,
        throughput=sums["qualified"] * 1e9 / spec.horizon,
        infidelity=error_sum / n if n else None,
        leakage=leak_sum / n if n else None,
        calibration_ns=calibration,
        blocking_ns=blocking,
        downtime_ns=unavailable,
        idle_ns=spent["idle"],
        work_ns=spent["work"],
        corrections=sum(e["kind"] == "program" for e in events),
        shots=spent["diagnostic_shots"] + spent["check_shots"],
        missed_useful=sums["requested"] - sums["qualified"],
    )
    return {"totals": totals, "batches": rows, "charges": dict(spent)}


def run(tape, policy, edits=None):
    edits = {str(k): v for k, v in (edits or {}).items()}
    events = schedule(tape.demand, policy, observer(tape), edits)
    return dict(
        policy=policy,
        edits=edits,
        tape_id=tape.identity,
        path_id=tape.path_id,
        events=events,
        **score(tape, events),
    )


def replay(tape, policies=("information", "value"), edits=None):
    if len(policies) != len(set(policies)) or not policies:
        raise ValueError("Choose distinct policies")
    return {
        "schema": "driftlock/1",
        "tape": asdict(tape),
        "limits": [ERROR_LIMIT, LEAK_LIMIT],
        "runs": [run(tape, p, (edits or {}).get(p)) for p in policies],
    }


def _same_tree(actual, expected, where):
    """Strict discrete replay with tolerance for independent floating-point arithmetic."""
    if isinstance(expected, dict):
        _require(
            isinstance(actual, dict) and actual.keys() == expected.keys(),
            "Fields differ in " + where,
        )
        for k, value in expected.items():
            _same_tree(actual[k], value, where + "." + k)
    elif isinstance(expected, (list, tuple)):
        _require(
            isinstance(actual, (list, tuple)) and len(actual) == len(expected),
            "Length differs in " + where,
        )
        for j, (a, b) in enumerate(zip(actual, expected, strict=True)):
            _same_tree(a, b, f"{where}[{j}]")
    elif isinstance(expected, float):
        # The rate divides tiny mutual information by a microsecond-scale cost.
        # About 2e-14 nats of cross-runtime rounding can become 5e-10 nats/s.
        atol = 1e-8 if where.endswith(".rate") else 1e-10
        _require(
            type(actual) in (int, float) and np.isclose(actual, expected, rtol=1e-9, atol=atol),
            "Recount failed for " + where,
        )
    else:
        _require(
            type(actual) is type(expected) and actual == expected, "Recount failed for " + where
        )


def verify(data):
    """Re-execute the controller and check the entire archived schedule, including forecasts."""
    tape = Tape.from_dict(data["tape"])
    _require(
        data["schema"] == "driftlock/1" and data["limits"] == [ERROR_LIMIT, LEAK_LIMIT],
        "Schema or threshold mismatch",
    )
    _require(bool(data["runs"]), "Missing schedules")
    verified = {}
    for record in data["runs"]:
        p = record["policy"]
        _require(p not in verified, "Duplicate policy")
        _require(
            record["tape_id"] == tape.identity and record["path_id"] == tape.path_id, "Wrong tape"
        )
        expected = schedule(tape.demand, p, observer(tape), record["edits"])
        _same_tree(record["events"], expected, "events")
        recounted = score(tape, record["events"])
        for key, value in recounted.items():
            _same_tree(record[key], value, key)
        verified[p] = recounted["totals"]["throughput"]
    return verified


def write_json(path, result):
    Path(path).write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
