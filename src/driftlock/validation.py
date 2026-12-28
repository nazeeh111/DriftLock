"""Numerical cross-checks. Independent density-matrix RHS and six-state score."""

import math
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.integrate import solve_ivp

from .clock import Clock, Trim
from .physics import MISMATCH, STANDARD, channel, channel_metrics, probe_populations, readout
from .pulses import DURATION, envelope
from .replay import run, score, write_json
from .response import Response, build_tables, passes, response
from .scenario import Demand, generate

CASES = ((0.0, 1.0), (0.62, 1.034), (-1.15, 0.935), (1.65, 1.105))
STEPS = (0.5, 0.25, 0.125, 0.0625)


def independent(pulse, detuning, gain, device, *, carrier=0.0, phase=0.0, reset_error=0.0):
    """DOP853 in a fixed reference, driven by a continuously turning complex envelope.

    No calls to the split propagator, matrix-vectorization helpers, or fast
    metric implementation. The pulse is a common input to both solvers.
    """
    n = device.levels
    states = np.array([[1, 0], [0, 1], [1, 1], [1, -1], [1, 1j], [1, -1j]], complex)
    states /= np.linalg.norm(states, axis=1)[:, None]
    target = states @ (np.array([[1, -1j], [-1j, 1]]) / np.sqrt(2))
    states = np.pad(states, ((0, 0), (0, n - 2)))
    levels = np.arange(n)
    states *= np.exp(-1j * phase * levels)
    initial = states[:, :, None] * states.conj()[:, None, :]
    lower = np.zeros((n, n))
    for j in range(n - 1):
        lower[j, j + 1] = math.sqrt(j + 1)
    drive_freq = 2 * math.pi * carrier / 1000
    energy = np.diag(
        2
        * math.pi
        / 1000
        * ((detuning + carrier) * levels + device.alpha_mhz * levels * (levels - 1) / 2)
    )
    loss = lower / math.sqrt(device.t1_ns)
    number = np.diag(levels) * math.sqrt(2 / device.tphi_ns)
    anti = (loss.T @ loss + number @ number) / 2

    def rhs(t, y):
        rho = y.reshape((-1, n, n))
        z = (
            gain
            * envelope(pulse, t, device.skew)
            * np.exp(-1j * (phase + drive_freq * t + reset_error))
        )
        h = energy + 0.5 * (z * lower.T + z.conjugate() * lower)
        return (
            -1j * (h @ rho - rho @ h)
            + loss @ rho @ loss.T
            + number @ rho @ number
            - anti @ rho
            - rho @ anti
        ).ravel()

    end = DURATION[pulse]
    solution = solve_ivp(
        rhs,
        (0, end),
        initial.ravel(),
        method="DOP853",
        rtol=2e-10,
        atol=1e-12,
        max_step=0.25,
        t_eval=[end],
    )
    if not solution.success:
        raise RuntimeError(solution.message)
    final = solution.y[:, -1].reshape((-1, n, n))
    unrotate = np.diag(np.exp(1j * levels * (phase + drive_freq * end)))
    final = unrotate @ final @ unrotate.conj().T
    trace_error = abs(np.trace(final, axis1=1, axis2=2) - 1).max()
    overlap = np.einsum("si,sij,sj->s", target.conj(), final[:, :2, :2], target).real
    leakage = np.trace(final[:, 2:, 2:], axis1=1, axis2=2).real
    return np.array([1 - overlap.mean(), leakage.mean()]), float(trace_error)


def phase_check():
    clock = Clock(Demand((6000,)))
    clock.tick(0, "idle", 301)
    clock.retune(0, Trim(2, 0))
    clock.tick(0, "idle", 509)
    clock.retune(0, Trim(1, 0))
    kw = {"phase": clock.radians, "carrier": clock.trim.mhz}
    cold, _ = independent("nominal", 0, 1, STANDARD)
    warm, _ = independent("nominal", 0, 1, STANDARD, **kw)
    # Negative control. A phase reset at the last retune is propagated to service.
    reset = -clock.events[-1]["phase"] * math.tau / 20000
    broken, _ = independent("nominal", 0, 1, STANDARD, reset_error=reset, **kw)
    return {
        "start_ns": clock.t,
        "carrier_mhz": clock.trim.mhz,
        "phase": clock.radians,
        "reference": cold.tolist(),
        "tracked": warm.tolist(),
        "reset": broken.tolist(),
        "discrepancy": float(abs(cold - warm).max()),
    }


def numerics():
    output = {}
    for label, dev in (("standard", STANDARD), ("mismatch", MISMATCH)):
        record = {}
        for pulse in DURATION:
            direct, trace = zip(
                *(independent(pulse, d, g, dev, carrier=0.7, phase=1.23) for d, g in CASES)
            )
            reference = np.array(direct)
            d, g = np.asarray(CASES).T
            steps = {str(dt): channel_metrics(channel(pulse, d, g, dev, dt)) for dt in STEPS}
            diff = {dt: abs(x - reference).max(axis=0).tolist() for dt, x in steps.items()}
            levels = {
                str(n): channel_metrics(channel(pulse, d, g, replace(dev, levels=n), 0.0625))
                for n in (3, 4, 5, 6)
            }
            gap = {
                str(n): abs(levels[str(n + 1)] - levels[str(n)]).max(0).tolist()
                for n in range(3, 6)
            }
            rng = np.random.default_rng(736)
            x, y = rng.uniform([-4.9, 0.781], [4.9, 1.267], size=(64, 2)).T
            c = channel(pulse, x, y, dev)
            exact = channel_metrics(c)
            grid = response(dev.skew)
            fit = grid.metrics[pulse](x, y)
            diag = {}
            if pulse == "nominal":
                pops = probe_populations(c, x, dev)
                for j, q in enumerate(grid.probes):
                    diag[q] = max(
                        float(abs(readout(pops[:, j], b) - grid.probability(q, x, y, b)).max())
                        for b in (-0.16, 0, 0.16)
                    )
            record[pulse] = {
                "reference": reference.tolist(),
                "trace_residual": max(trace),
                "step_max_abs": diff,
                "step_values": {k: v.tolist() for k, v in steps.items()},
                "level_max_abs": gap,
                "level_values": {k: v.tolist() for k, v in levels.items()},
                "grid_max_abs": abs(exact - fit).max(0).tolist(),
                "grid_disagreements": int(np.sum(passes(exact) != passes(fit))),
                "probability_max_abs": diag,
            }
        output[label] = record
    return {
        "cases": CASES,
        "order": ["infidelity", "leakage"],
        "devices": output,
        "phase": phase_check(),
    }


def rescore(folder, seeds=range(40001, 40009)):
    """Hold observations, actions and timestamps fixed, change only the physical scorer."""
    output = []
    for n in (3, 4):
        filename = folder / f"rescore{n}.npz"
        build_tables(
            filename,
            dt=0.0625,
            n=21,
            devices=tuple(replace(d, levels=n) for d in (STANDARD, MISMATCH)),
        )
        for regime in ("gradual", "mismatch"):
            surface = Response(regime == "mismatch", filename)
            for seed in seeds:
                tape = generate(regime, seed)
                for policy in ("nominal", "robust", "information", "value"):
                    original = run(tape, policy)
                    new = score(tape, original["events"], surfaces=surface)["totals"]
                    old = original["totals"]
                    output.append(
                        {
                            "regime": regime,
                            "seed": seed,
                            "policy": policy,
                            "levels": n,
                            "old": old["qualified"],
                            "new": new["qualified"],
                            "delta": new["throughput"] - old["throughput"],
                        }
                    )
    return output


def main():
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--rescore", action="store_true")
    p.add_argument(
        "--scratch", type=Path, help="keep higher-level response grids in this local directory"
    )
    args = p.parse_args()
    if args.rescore:
        if args.scratch:
            args.scratch.mkdir(exist_ok=True, parents=True)
            data = rescore(args.scratch)
        else:
            with TemporaryDirectory() as folder:
                data = rescore(Path(folder))
    else:
        data = numerics()
    write_json(args.out, data)


if __name__ == "__main__":
    main()
