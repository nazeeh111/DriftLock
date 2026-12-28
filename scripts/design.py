"""Reproduce the ensemble design on a fixed synthetic grid, before evaluating any path.

Optimize unitary trace overlap including leakage. Exact piecewise-constant
derivatives use divided differences in the instantaneous energy eigenbasis.
The benchmark additionally includes decoherence and a finer time mesh.
"""

import argparse

import numpy as np
from scipy.optimize import minimize

from driftlock.pulses import DURATION, NOMINAL, ROBUST, basis
from driftlock.reuse import rotation


def single(name, dt, levels):
    length = DURATION[name]
    design = basis(name, np.arange(dt / 2, length, dt))
    target = np.zeros((levels, levels), complex)
    target[:2, :2] = rotation("x", np.pi / 2)
    a = np.diag(np.sqrt(np.arange(1, levels)), 1)
    if name == "robust":
        d, g = np.meshgrid([-1.15, 0, 1.15], [-0.065, 0, 0.065])
        d, g = d.ravel(), 1 + g.ravel()
    else:
        d, g = np.array([0.0]), np.array([1.0])
    weight = (1 + 4 * ((d == 0) & (g == 1))).astype(float)
    weight /= weight.sum()
    diag = (
        0.002
        * np.pi
        * (d[:, None] * np.arange(levels) - 115 * np.arange(levels) * (np.arange(levels) - 1))
    )
    static = np.eye(levels) * diag[:, :, None]
    drive = 0.5 * (design[..., None, None] * a.T + design.conj()[..., None, None] * a)

    def loss(param):
        ham = (
            static[None, :]
            + g[None, :, None, None] * np.einsum("tpij,p->tij", drive, param)[:, None]
        )
        w, v = np.linalg.eigh(ham)
        vt = v.conj().swapaxes(-1, -2)
        u = (v * np.exp(-1j * dt * w)[..., None, :]) @ vt
        forward = np.empty_like(u)
        q = np.broadcast_to(np.eye(levels), (len(d), levels, levels))
        for i, step in enumerate(u):
            forward[i] = q
            q = step @ q
        overlap = np.einsum("ij,bij->b", target.conj(), q) / 2
        err = 1 - abs(overlap) ** 2
        # Trace of U_target^dagger U_N ... dU_t ... U_1 by cyclicity.
        after = np.empty_like(u)
        q = np.broadcast_to(target.conj().T, (len(d), levels, levels))
        for i in range(len(u) - 1, -1, -1):
            after[i] = q
            q = q @ u[i]
        m = vt @ (forward @ after) @ v
        w1, w2 = w[..., None, :], w[..., :, None]
        divided = -1j * dt * np.exp(-0.5j * dt * (w1 + w2)) * np.sinc(dt * (w1 - w2) / (2 * np.pi))
        factor = (v @ (m * divided) @ vt) * (g * weight * overlap.conj())[None, :, None, None]
        grad = -np.einsum("tbij,tpji->p", factor, drive, optimize=True).real
        amp = design @ param
        excess = np.maximum(abs(amp) - 0.47, 0)
        penalty = 0.05 * excess @ excess
        grad += 0.10 * (design.conj().T @ (excess * amp / (abs(amp) + 1e-15))).real
        return (weight @ err + penalty) * 1e5, grad * 1e5

    return loss


def objective(name, dt):
    qutrit = single(name, dt, 3)
    if name == "nominal":
        return qutrit
    extended = single(name, dt, 4)

    def joint(x):
        a, u = qutrit(x)
        b, v = extended(x)
        return 0.5 * (a + b), 0.5 * (u + v)

    return joint


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--starts", type=int, default=6)
    p.add_argument("--skip", type=int, default=0)
    p.add_argument("--refine", action="store_true")
    args = p.parse_args()
    rng = np.random.default_rng(3539)
    for name in DURATION:
        dt = 0.125 if args.refine or name == "nominal" else 0.375
        f = objective(name, dt)
        for i in range(1 if name == "nominal" or args.refine else args.starts):
            x0 = np.array(NOMINAL if name == "nominal" else ROBUST, dtype=float)
            if name == "nominal" and not args.refine:
                x0 = np.array([1.5730339362253454, 0.5446848472396977])
            if name == "robust" and not args.refine:
                x0 = rng.normal(0, 2, len(x0))
                x0[0] += np.pi / 2
                x0[2] += 5
            if name == "robust" and i < args.skip:
                continue
            if i in (0, args.skip):
                h = 1e-5
                v = np.linspace(0.1, 0.6, len(x0))
                np.testing.assert_allclose(
                    (f(x0 + v * h)[0] - f(x0 - v * h)[0]) / (2 * h),
                    f(x0)[1] @ v,
                    rtol=1e-4,
                    atol=1e-4,
                )
            fit = minimize(
                f,
                x0,
                method="L-BFGS-B",
                jac=True,
                options={"maxiter": 550, "ftol": 1e-13, "gtol": 1e-7},
            )
            dense = basis(name, np.linspace(0, DURATION[name], 1001)) @ fit.x
            print(name, i, fit.nit, fit.fun, abs(dense).max(), fit.x.tolist(), flush=True)
