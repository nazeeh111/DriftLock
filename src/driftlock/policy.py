"""Decision rules whose inputs contain only a posterior, a trim and the public order book."""

from functools import lru_cache

import numpy as np

from .clock import ROUTE, intervention_ns, probe_ns
from .inference import CONTROLS, STATES, binomial, count_information, marginal, model
from .physics import PROBES
from .pulses import DURATION

POLICIES = ("nominal", "robust", "periodic", "point", "information", "gated", "value")
HORIZON = 3
PERIOD = 4


@lru_cache(maxsize=len(CONTROLS))
def actions(trim):
    # Exact ties go to the hold or, next, the smallest bounded movement.
    nearby = sorted(
        (t for t in CONTROLS if trim.reachable(t)),
        key=lambda t: (t.f - trim.f) ** 2 + (t.a - trim.a) ** 2,
    )
    return tuple(nearby), np.stack([model(t)[1][::3] for t in nearby])


def capacity(spec, batch, available):
    """Frozen-state rollout over up to H batches, with no further interventions."""
    dt = DURATION["nominal"]
    current = min(spec.requests[batch], available // dt)
    future = sum(min(n, spec.batch_ns // dt) for n in spec.requests[batch + 1 : batch + HORIZON])
    return current + future


def terminal(spec, batch, trim, remaining):
    trims, ok = actions(trim)
    extra = intervention_ns(spec)
    hold = capacity(spec, batch, remaining)
    if remaining < extra:
        return trims[:1], ok[:1] * hold
    values = ok * capacity(spec, batch, remaining - extra)
    values[0] = ok[0] * hold
    return trims, values


def candidates(p, spec, batch, trim):
    """Score every admissible first action, including continued service.

    Only a fresh measurement authorizes a control change. For each count the
    terminal choice maximizes expected useful work after its own time costs.
    The predictive mass is included in the unnormalized joint below.
    """
    remaining = spec.batch_ns - ROUTE
    base = capacity(spec, batch, remaining) * float(p @ model(trim)[1])
    options = {"continue": {"nats": 0.0, "rate": 0.0, "expected": base, "ns": ROUTE}}
    for probe in PROBES:
        cost = probe_ns(probe, spec)
        if cost > remaining:
            continue
        like = binomial(probe, trim, spec.shots)
        joint = marginal(like * p)
        ig = count_information(joint)
        _, rewards = terminal(spec, batch, trim, remaining - cost)
        by_count = joint @ rewards.T
        options[probe] = {
            "nats": ig,
            "rate": ig * 1e9 / (ROUTE + cost),
            "expected": float(by_count.max(axis=1).sum()),
            "ns": ROUTE + cost,
        }
    return options


def plan(policy, p, spec, batch, trim):
    if policy == "periodic":
        pair = ("train", "ramsey+")
        ok = batch % PERIOD == 0 and ROUTE + sum(probe_ns(q, spec) for q in pair) <= spec.batch_ns
        return (pair if ok else ()), {}
    table = candidates(p, spec, batch, trim)
    by_rate = max(table, key=lambda q: table[q]["rate"])
    by_work = max(table, key=lambda q: table[q]["expected"])
    if policy == "value":
        chosen = by_work
    elif policy == "gated" and table[by_rate]["expected"] <= table["continue"]["expected"]:
        chosen = "continue"
    elif policy in ("information", "point", "gated"):
        chosen = by_rate
    else:
        raise ValueError("Unknown feedback policy")
    return (() if chosen == "continue" else (chosen,)), table


def recommend(policy, p, spec, batch, trim, remaining):
    trims, rewards = terminal(spec, batch, trim, remaining)
    values = rewards @ marginal(p)
    i = int(np.argmax(values))
    if policy in ("point", "periodic"):
        mu = p @ STATES
        i = min(
            range(len(trims)),
            key=lambda j: (
                ((trims[j].mhz - mu[0]) / 0.35) ** 2 + ((trims[j].a * 0.02 - mu[1]) / 0.02) ** 2
            ),
        )
    best_change = None if len(trims) == 1 else trims[int(np.argmax(values[1:])) + 1]
    return (
        trims[i],
        best_change,
        float(values[0]),
        float(max(values[1:])) if len(values) > 1 else None,
    )
