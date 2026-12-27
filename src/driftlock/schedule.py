"""Serial control protocol. The only measurement interface returns an integer count."""

from .clock import (
    CHECKS,
    OBSERVE,
    READOUT,
    RESET,
    ROUTE,
    UPDATE,
    Clock,
    Trim,
    intervention_ns,
    probe_ns,
    shot_ns,
)
from .inference import INITIAL, model, predict, summary, update
from .physics import PROBES
from .policy import POLICIES, plan, recommend
from .pulses import DURATION
from .reuse import wilson


def _edits(edits, batches):
    parsed = {}
    for key, item in edits.items():
        b = int(key)
        if str(b) != str(key) or not 0 <= b < batches or b in parsed or not isinstance(item, dict):
            raise ValueError("Invalid branch batch")
        if set(item) - {"probe", "apply"}:
            raise ValueError("Only probe and apply may be edited")
        if item.get("probe", "auto") not in ("auto", "continue", *PROBES):
            raise ValueError("Unknown diagnostic")
        apply = item.get("apply", "auto")
        if isinstance(apply, list):
            if len(apply) != 2:
                raise ValueError("Use [frequency step, amplitude step]")
            Trim(*apply)
        elif apply not in ("auto", "hold", "correct"):
            raise ValueError("Use auto, hold, correct or a trim pair")
        parsed[b] = item
    return parsed


def schedule(spec, policy, observe, edits=None):
    """Run a policy without access to seeds, regimes, hidden parameters or scores."""
    if policy not in POLICIES:
        raise ValueError("Unknown policy")
    clock = Clock(spec)
    p = INITIAL.copy()
    fixed = policy in DURATION
    pulse = policy if fixed else "nominal"
    edits = _edits(edits or {}, len(spec.requests))
    if fixed and edits:
        raise ValueError("Select a feedback policy before editing a branch")

    def sample(probe, role, n, index):
        nonlocal p
        stride = shot_ns(probe, spec)
        k = observe(batch, clock.t, clock.trim, probe, role, index, n)
        event = clock.tick(
            batch,
            role,
            n * stride,
            probe=probe,
            shots=n,
            bright=k,
            index=index,
            reset_ns=RESET,
            pulse_ns=PROBES[probe],
            readout_ns=READOUT,
            wait_ns=spec.extra_ns,
            interval=list(wilson(k, n)),
        )
        p = update(p, probe, clock.trim, n, k)
        event["posterior"] = summary(p)
        event["pass_probability"] = float(p @ model(clock.trim)[1])

    for batch, count in enumerate(spec.requests):
        deadline = (batch + 1) * spec.batch_ns
        if not fixed:
            if batch:
                p = predict(p)
            seq, options = plan(policy, p, spec, batch, clock.trim)
            change = edits.get(batch, {})
            forced = change.get("probe", "auto")
            if forced != "auto":
                seq = () if forced == "continue" else (forced,)
            if ROUTE + sum(probe_ns(q, spec) for q in seq) > spec.batch_ns:
                raise ValueError("Edited diagnostic exceeds the deadline")
            control = change.get("apply", "auto")
            if not seq and control not in ("auto", "hold"):
                raise ValueError("A correction needs a fresh diagnostic")
            clock.tick(
                batch, "decision", ROUTE, choices=options, probes=list(seq), prior=summary(p)
            )
            for i, probe in enumerate(seq):
                sample(probe, "diagnostic", spec.shots, i)
                block = clock.tick(batch, "update", UPDATE)
            if seq:
                advised, best, unchanged, changed = recommend(
                    policy, p, spec, batch, clock.trim, deadline - clock.t
                )
                target = advised
                if control == "hold":
                    target = clock.trim
                elif control == "correct":
                    if best is None:
                        raise ValueError("No time for a correction and recovery check")
                    target = best
                elif isinstance(control, list):
                    target = Trim(*control)
                block.update(
                    suggested=[advised.f, advised.a],
                    applied=[target.f, target.a],
                    hold_value=unchanged,
                    change_value=changed,
                )
                if target != clock.trim:
                    if intervention_ns(spec) > deadline - clock.t:
                        raise ValueError("The recovery check must fit the deadline")
                    clock.retune(batch, target)
                    before = float(p @ model(target)[1])
                    for j, check in enumerate(CHECKS):
                        sample(check, "check", spec.check_shots, j)
                    after = float(p @ model(target)[1])
                    clock.tick(
                        batch,
                        "assessment",
                        OBSERVE,
                        before=before,
                        after=after,
                        status="supported" if after >= 0.9 else "uncertain",
                    )
        duration = DURATION[pulse]
        served = min(count, (deadline - clock.t) // duration)
        clock.tick(batch, "work", served * duration, pulse=pulse, count=served, requested=count)
        if deadline > clock.t:
            clock.tick(batch, "idle", deadline - clock.t)
    return clock.events
