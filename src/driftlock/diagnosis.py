"""A selected, non-held-out example in which a second probe resolves a sign ambiguity."""

from dataclasses import asdict
from math import log

from scipy.stats import binom

from .clock import Trim
from .inference import INITIAL, local_rates, predict, update
from .replay import run
from .response import ERROR_LIMIT, LEAK_LIMIT, response
from .scenario import Demand, Tape


def example():
    demand = Demand((9800, 9800, 9800), batch_ns=240000, shots=88, check_shots=40)
    return Tape(demand, 5, ((0, 1.05, 0.04, 0.0), (demand.horizon, 1.05, 0.04, 0.0)))


def branches():
    first = {"0": {"probe": "train", "apply": "hold"}, "2": {"probe": "continue"}}
    return [
        {"policy": "information", "edits": {**first, "1": {"apply": "hold"}}},
        {"policy": "information", "edits": first},
    ]


def demonstrate():
    tape = example()
    runs = [run(tape, **b) for b in branches()]
    events = runs[1]["events"]
    trial = [e for e in events if e["kind"] == "diagnostic"]
    control = next(e for e in events if e["kind"] == "program")
    split = next(i for i, e in enumerate(events) if e["batch"] == 1 and e["kind"] == "update")
    if runs[0]["events"][:split] != events[:split]:
        raise ValueError("Counterfactual did not preserve the observed prefix")
    # These two candidate explanations are diagnostic likelihood examples, not the inference prior.
    hypotheses = [(-1.05, 0.04), (1.05, 0.04)]
    contrast = []
    for event in trial:
        q = event["probe"]
        p = [float(response().probability(q, d, 1 + g)) for d, g in hypotheses]
        log_likelihood = binom.logpmf(event["bright"], event["shots"], p)
        contrast.append(
            {
                "probe": q,
                "k": event["bright"],
                "n": event["shots"],
                "probability": p,
                "log10_likelihood_ratio": float((log_likelihood[1] - log_likelihood[0]) / log(10)),
            }
        )
    prior = predict(
        update(INITIAL, trial[0]["probe"], Trim(), trial[0]["shots"], trial[0]["bright"])
    )
    result = {
        "hypotheses": hypotheses,
        "evidence": contrast,
        "local_nats_per_second": local_rates(prior, Trim(), tape.demand),
        "frequency_mhz": Trim(*control["to"]).mhz,
        "drive_multiplier": Trim(*control["to"]).gain,
        "assessment": next(e for e in events if e["kind"] == "assessment"),
        "qualified": [r["totals"]["qualified"] for r in runs],
    }
    return {
        "schema": "driftlock/branches/1",
        "limits": [ERROR_LIMIT, LEAK_LIMIT],
        "tape": asdict(tape),
        "runs": runs,
        "diagnosis": result,
    }
