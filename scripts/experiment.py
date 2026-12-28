"""Compare fitted randomized benchmarking observables with published experimental points.

Hyyppä et al., PRX Quantum 5, 030353 (2024), arXiv:2402.17757v2,
Fig. 3(d,e) and Sec. III. Only the reported aggregates are used. No fitted
device parameters come from the comparison targets.
"""

import argparse
from collections import deque
from pathlib import Path

import numpy as np
from scipy.linalg import expm
from scipy.optimize import brentq, curve_fit, minimize_scalar

from driftlock.physics import channel_metrics, phase_channel
from driftlock.replay import write_json
from driftlock.reuse import rotation

# (measurement, quoted uncertainty), native gate, not per Clifford.
POINTS = {
    ("cosine", 6.25): {"error": (7.3e-4, 0.5e-4), "leakage": (4.1e-4, 0.9e-4)},
    ("fast", 6.25): {"error": (1.8e-4, 0.2e-4), "leakage": (1.8e-5, 0.5e-5)},
    ("cosine", 10.8): {"error": (1.84e-4, 0.06e-4)},
    ("fast", 7.9): {"error": (1.56e-4, 0.07e-4)},
}
ALPHA = -0.212 * 2 * np.pi
N = 4
NUM = np.arange(N)
E = np.diag(ALPHA * NUM * (NUM - 1) / 2)
A = np.diag(np.sqrt(NUM[1:]), 1)
ID = np.eye(N)
GAP = 0.41


def envelope_basis(family, length):
    """Unit-area cosine series from integrated continuous Fourier power, Eqs. (2)-(5)."""
    if family == "cosine":
        return np.array([1.0])
    nodes, weights = np.polynomial.legendre.leggauss(96)
    n = np.arange(1, 5)
    gram = np.zeros((4, 4))
    for lo, hi, ratio in ((0.194, 0.214, 5.0), (0.450, 1.0, 1.0)):
        x = length * (lo + (nodes[:, None] + 1) * (hi - lo) / 2)
        # sinc of a shifted integer harmonic carries a (-1)^n phase.
        basis = np.sinc(x) - (-1.0) ** n * (np.sinc(x - n) + np.sinc(x + n)) / 2
        gram += ratio * (hi - lo) / 2 * (basis.T * weights) @ basis
    u = np.linalg.solve(gram, np.ones(4))
    return u / u.sum()


def pulses(family, length, step):
    m = int(np.ceil(length / step))
    dt = length / m
    c = envelope_basis(family, length)
    w = np.arange(1, len(c) + 1) * 2 * np.pi / length
    arg = (np.arange(m) + 0.5)[:, None] * dt * w
    i = (1 - np.cos(arg)) @ c / length
    derivative = np.sin(arg) @ (c * w) / length
    return dt, c, i, -derivative / ALPHA


def unit_steps(z, dt):
    h = E + 0.5 * (z[:, None, None] * A.T + z.conj()[:, None, None] * A)
    w, v = np.linalg.eigh(h)
    return (v * np.exp(-1j * w * dt)[:, None, :]) @ v.conj().transpose(0, 2, 1)


def calibrate(i, q, dt):
    """Adjust area for half excitation, then minimize mean coherent leakage.
    Virtual phases compensate equal-axis phase error. Experimental y values
    are never passed to this optimization.
    """
    gap = np.diag(np.exp(-1j * GAP * E.diagonal()))

    def unitary(area, beta):
        steps = unit_steps(area * (i + 1j * beta * q), dt)
        return gap @ product(steps)

    def tune(beta):
        area = brentq(lambda a: abs(unitary(a, beta)[1, 0]) ** 2 - 0.5, 1.0, 2.25, xtol=1e-10)
        u = unitary(area, beta)
        return float((abs(u[2:, :2]) ** 2).sum() / 2), area, u

    result = minimize_scalar(
        lambda b: tune(b)[0], method="bounded", bounds=(0.6, 1.35), options={"xatol": 2e-7}
    )
    if not result.success:
        raise RuntimeError(result.message)
    _, area, u = tune(result.x)
    angle = np.angle(u[0, 0] / u[1, 1]) / 2
    return float(area), float(result.x), float(angle)


def product(steps):
    x = ID
    for u in steps:
        x = u @ x
    return x


def dissipator():
    # Follow the paper's specified jump operator convention in Appendix C.
    result = np.zeros((N * N, N * N))
    for jump in (
        A * np.sqrt(1.02 / 35000),
        A.T * np.sqrt(0.02 / 35000),
        np.diag(NUM) / np.sqrt(40000),
    ):
        h = jump.T @ jump
        result += np.kron(jump, jump) - 0.5 * (np.kron(h, ID) + np.kron(ID, h.T))
    return result


def simulated_gate(family, duration, step):
    dt, c, i, q = pulses(family, duration - GAP, step)
    area, beta, angle = calibrate(i, q, dt)
    d = dissipator()
    half = expm(0.5 * dt * d)
    gate = np.eye(N * N)
    for u in unit_steps(area * (i + 1j * beta * q), dt):
        gate = half @ np.kron(u, u.conj()) @ half @ gate
    drift = -1j * (np.kron(E, ID) - np.kron(ID, E))
    gate = expm((d + drift) * GAP) @ gate
    v = np.diag(np.exp(1j * angle * NUM))
    vz = np.kron(v, v.conj())
    gate = vz @ gate @ vz
    idle = expm((d + drift) * duration)
    return gate, idle, {"area": area, "beta": beta, "half_phase": angle, "weights": c.tolist()}


def cliffords():
    """Breadth-first words on the four signed quarter turns. The identity costs a slot."""
    generators = [
        rotation(axis, s * np.pi / 2) for axis, s in (("x", 1), ("x", -1), ("y", 1), ("y", -1))
    ]
    words = []
    ideals = []

    def find(u):
        for j, v in enumerate(ideals):
            if abs(np.vdot(v, u)) > 1.999999:
                return j

    todo = deque([(np.eye(2), ())])
    while todo:
        mat, word = todo.popleft()
        if find(mat) is None:
            ideals.append(mat)
            words.append(word)
            for j, g in enumerate(generators):
                todo.append((g @ mat, word + (j,)))
    if len(words) != 24:
        raise RuntimeError("Incomplete Clifford group")
    # next = step * previous, all up to an ideal global phase.
    # Thus step = next * previous^(-1).
    which = np.array([[find(n @ p.conj().T) for p in ideals] for n in ideals])
    inverse = [find(p.conj().T) for p in ideals]
    words[0] = (4,)
    return words, which, inverse


def rb(gate, idle):
    words, which, inverse = cliffords()
    ng = float(np.mean(list(map(len, words))))
    steps = [phase_channel(gate, t) for t in (0, np.pi, np.pi / 2, -np.pi / 2)] + [idle]
    channels = np.array([product_channel([steps[j] for j in word]) for word in words])
    d = N * N
    advance = channels[which].transpose(0, 2, 1, 3).reshape(24 * d, 24 * d) / 24
    # The state stores the joint, unnormalized density conditioned on each ideal product.
    stride = np.linalg.matrix_power(advance, 50)
    rho = np.zeros(24 * d, complex)
    rho[0] = 1.0
    lengths = np.arange(0, 2501, 50)
    pop = []
    for _ in lengths:
        recovered = np.einsum("gij,gj->i", channels[inverse], rho.reshape(24, d))
        pop.append(recovered[:: N + 1].real)
        rho = stride @ rho
    pop = np.array(pop)
    if np.max(abs(pop.sum(1) - 1)) > 1e-7:
        raise ValueError("Clifford propagation lost trace")

    def fit(y, init):
        def decay(m, a, b, r):
            return a + b * np.exp(-m * r)

        best, _ = curve_fit(
            decay,
            lengths,
            y,
            p0=init,
            bounds=([0, -1, 1e-9], [1, 1, 0.1]),
            ftol=1e-12,
            xtol=1e-12,
            gtol=1e-12,
            max_nfev=5000,
        )
        a, _, r = best
        return (
            float(a),
            float(-np.expm1(-r)),
            float(np.sqrt(np.mean((decay(lengths, *best) - y) ** 2))),
        )

    _, one_p, rmse_g = fit(pop[:, 0], (0.46, 0.54, 0.002))
    asym, one_lambda, rmse_f = fit(pop[:, 2], (0.1, -0.1, 0.002))
    return {
        "error": one_p / (2 * ng),
        "leakage": asym * one_lambda / ng,
        "native_per_clifford": ng,
        "fit_rmse": [rmse_g, rmse_f],
        "lengths": lengths.tolist(),
        "ground": pop[:, 0].tolist(),
        "f": pop[:, 2].tolist(),
    }


def product_channel(mats):
    group = np.eye(N * N)
    for m in mats:
        group = m @ group
    return group


def experiment(step=0.02):
    records = []
    for (family, duration), measured in POINTS.items():
        gate, idle, parameters = simulated_gate(family, duration, step)
        out = rb(gate, idle)
        row = {
            "family": family,
            "duration": duration,
            "calibration": parameters,
            "direct": channel_metrics(gate).tolist(),
            "rb": out,
            "reported": measured,
            "difference": {key: out[key] - v[0] for key, v in measured.items()},
        }
        print(
            family,
            duration,
            parameters["beta"],
            out["native_per_clifford"],
            out["error"],
            out["leakage"],
            row["difference"],
            flush=True,
        )
        records.append(row)
    return {
        "source": "https://arxiv.org/pdf/2402.17757v2#page=7",
        "step_ns": step,
        "records": records,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("results/experiment.json"))
    p.add_argument("--step", type=float, default=0.02)
    args = p.parse_args()
    write_json(args.out, experiment(args.step))
