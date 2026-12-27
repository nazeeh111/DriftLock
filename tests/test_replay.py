import copy
import inspect
import json

import numpy as np
import pytest

from driftlock.clock import Trim
from driftlock.inference import INITIAL, binomial, information, predict, summary, update
from driftlock.policy import POLICIES, candidates, plan
from driftlock.replay import audit, replay, run, verify
from driftlock.scenario import Demand, Tape, generate
from driftlock.schedule import schedule


def test_shared_trajectory_and_integer_conservation(tmp_path):
    tape = generate("abrupt", 41, batches=3)
    tape.save(tmp_path / "t.json")
    assert tape == Tape.load(tmp_path / "t.json")
    a = generate("abrupt", 41, extra_ns=2000, batches=3)
    assert a.path_id == tape.path_id and a.demand.requests == tape.demand.requests
    runs = replay(tape, POLICIES)["runs"]
    assert len({r["tape_id"] for r in runs}) == 1
    for r in runs:
        t = r["totals"]
        assert (
            t["horizon_ns"] == tape.demand.horizon == t["work_ns"] + t["idle_ns"] + t["downtime_ns"]
        )
        assert t["downtime_ns"] == t["calibration_ns"] + t["blocking_ns"]
        assert sum(tape.demand.requests) == t["qualified"] + t["missed"] + t["rejected"]
        assert t["throughput"] == pytest.approx(t["qualified"] * 1e9 / tape.demand.horizon)


def test_recount_and_falsification():
    data = json.loads(json.dumps(replay(generate(seed=8, batches=2))))
    assert set(verify(data)) == {"value", "information"}
    x = copy.deepcopy(data)
    x["runs"][0]["totals"]["qualified"] += 1
    with pytest.raises(ValueError, match="Recount"):
        verify(x)
    y = data["runs"][0]["events"]
    y[0]["end"] += 1
    with pytest.raises(ValueError):
        audit(Tape.from_dict(data["tape"]).demand, y)


def test_no_oracle_or_lookahead():
    assert list(inspect.signature(plan).parameters) == ["policy", "p", "spec", "batch", "trim"]
    d = Demand((5000, 6000, 5500))
    nominal = Tape(d, 45, ((0, 0, 0, 0), (d.horizon, 0, 0, 0)))
    changed = Tape(d, 45, ((0, 0, 0, 0), (d.batch_ns, 0, 0, 0), (d.horizon, 2.5, -0.1, -0.14)))
    for policy in ("information", "value"):

        def prefix(t, policy=policy):
            return [e for e in run(t, policy)["events"] if e["batch"] == 0]

        assert prefix(nominal) == prefix(changed)
    # Injected counts are the only feedback interface.
    log = schedule(d, "information", lambda b, t, tr, q, role, i, n: n // 2)
    assert all("truth" not in e for e in log)


def test_posterior_and_common_action_space():
    spec = Demand((5000, 6000))
    p = predict(INITIAL)
    like = binomial("ramsey+", Trim(), spec.shots)
    np.testing.assert_allclose(like.sum(0), 1)
    assert p.sum() == pytest.approx(1) and information(p, like) > 0
    posterior = update(p, "ramsey+", Trim(), spec.shots, 8)
    assert summary(posterior)["mean"][0] > 0 and posterior.sum() == pytest.approx(1)
    a = plan("value", p, spec, 0, Trim())[1]
    b = plan("information", p, spec, 0, Trim())[1]
    assert a == b and a["continue"]["ns"] > 0
    assert a["ramsey-"]["expected"] > a["continue"]["expected"]
    busy = Demand((7200, 7200))
    table = candidates(p, busy, 0, Trim())
    assert max(table, key=lambda k: table[k]["expected"]) == "continue"
    assert max(table, key=lambda k: table[k]["rate"]) != "continue"
    assert list(candidates(p, Demand((4000,), extra_ns=9000), 0, Trim())) == ["continue"]


def test_fork_and_fresh_checks():
    tape = generate("gradual", 111, batches=3)

    def force(mode):
        return run(tape, "information", {1: {"apply": mode}})["events"]

    hold, change = force("hold"), force("correct")
    idx = next(i for i, e in enumerate(hold) if e["batch"] == 1 and e["kind"] == "update")
    assert hold[:idx] == change[:idx]
    assert hold[idx]["end"] == change[idx]["end"]
    assert [e["kind"] for e in change[idx + 1 : idx + 6]] == [
        "program",
        "settle",
        "check",
        "check",
        "assessment",
    ]
    assert hold[idx + 1]["kind"] == "work"
    with pytest.raises(ValueError, match="fresh"):
        run(tape, "value", {0: {"probe": "continue", "apply": "correct"}})
    with pytest.raises(ValueError):
        run(tape, "value", {0: {"probe": "short", "apply": [6, 5]}})


def test_unserved_not_free_credit():
    tape = Tape(Demand((0,)), 1, ((0, 0.0, 0.0, 0.0), (144000, 0.0, 0.0, 0.0)))
    t = run(tape, "nominal")["totals"]
    assert t["served"] == t["throughput"] == 0
    assert t["infidelity"] is None and t["leakage"] is None
    assert t["idle_ns"] == 144000
