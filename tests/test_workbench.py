import json
from copy import deepcopy
from dataclasses import asdict, replace

import numpy as np
import pytest

from driftlock.clock import ROUTE, Trim, intervention_ns, probe_ns
from driftlock.diagnosis import demonstrate
from driftlock.inference import JUMP, binomial, model
from driftlock.physics import PROBES
from driftlock.policy import candidates, terminal
from driftlock.replay import replay, run, verify
from driftlock.scenario import Demand, Tape, generate
from driftlock.study import estimates, paired_fork
from driftlock.workbench import compare, recount


def test_value_of_information_by_explicit_conditioning():
    spec = Demand((5000, 5700, 4400, 7100))
    choices = candidates(JUMP, spec, 0, Trim())
    for q in PROBES:
        trims, values = terminal(spec, 0, Trim(), spec.batch_ns - probe_ns(q, spec) - ROUTE)
        assert trims[0] == Trim()
        expected = 0
        for row in binomial(q, Trim(), spec.shots):
            prob = row @ JUMP
            conditional = (JUMP * row / prob).reshape(-1, 3).sum(axis=1)
            expected += prob * max(values @ conditional)
        assert expected == pytest.approx(choices[q]["expected"], abs=2e-8)
    assert np.all(model(Trim())[0]["reference"] > 0)


def test_most_expensive_cell_is_infeasible():
    tape = generate("abrupt", 51, extra_ns=2000)
    d = tape.demand
    assert min(ROUTE + probe_ns(q, d) + intervention_ns(d) for q in PROBES) == 183684 > d.batch_ns
    a, b = replay(tape)["runs"]
    assert a["totals"]["corrections"] == b["totals"]["corrections"] == 0
    assert a["totals"]["shots"] == 16 * 40 and not b["totals"]["shots"]
    assert b["totals"]["downtime_ns"] == 16 * ROUTE


def test_diagnosis_is_an_observed_fork():
    demo = demonstrate()
    report = demo["diagnosis"]
    assert abs(report["evidence"][0]["log10_likelihood_ratio"]) < 0.4
    assert report["evidence"][1]["log10_likelihood_ratio"] > 10
    assert report["assessment"]["before"] < 0.9 < report["assessment"]["after"]
    assert report["qualified"] == [0, 12866]
    assert recount(demo)["A"] == 0
    assert [r["events"] for r in compare({"example": True})["runs"]] == [
        r["events"] for r in demo["runs"]
    ]


def test_replay_checks_forecasts_charges_and_breakdown():
    replayed = replay(generate(seed=27, batches=1))
    for level in ("charges", "batches", "events"):
        tampered = deepcopy(replayed)
        r = tampered["runs"][0]
        if level == "charges":
            r["charges"]["diagnostic"] += 10
        if level == "batches":
            r["batches"][0]["qualified"] += 1
        if level == "events":
            r["events"][0]["choices"]["train"]["expected"] += 1
        with pytest.raises(ValueError):
            verify(tampered)


def test_numeric_knot_roundtrip_and_rejections():
    data = asdict(generate(seed=9, batches=2))
    tape = Tape.from_dict(data)
    normalized = json.loads(json.dumps(data))
    normalized["knots"][0][0] = 0
    normalized["knots"][-1][0] = int(normalized["knots"][-1][0])
    assert Tape.from_dict(normalized).identity == tape.identity
    for value in ("0", False, float("nan")):
        normalized["knots"][0][0] = value
        with pytest.raises(ValueError):
            Tape.from_dict(normalized)
    with pytest.raises(ValueError):
        replace(tape, knots=tape.knots[::-1])


def test_fixed_fork_and_paired_estimator():
    tape = generate("quiet", 31, batches=7)
    original = run(tape, "information")
    arms, common = paired_fork(tape, original)
    assert common["fork_ns"] > 6 * tape.demand.batch_ns
    assert len(common["state_id"]) == 64
    assert arms["correct"]["totals"]["corrections"] == arms["hold"]["totals"]["corrections"] + 1
    a = list(estimates([[3, 1], [1, 1], [2, 1]], ["x", "y"]))
    assert a[0]["mean"] == 2 and a[1]["low"] == a[1]["high"] == 1
