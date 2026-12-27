"""Joint finite-shot inference. This module never sees a trajectory or its identifier."""

from functools import lru_cache

import numpy as np
from scipy.special import gammaln, xlogy

from .clock import ROUTE, Trim, probe_ns
from .physics import PROBES, readout
from .response import passes, response
from .reuse import local_information

F = np.arange(-8, 9) * 0.35
A = np.arange(-7, 8) * 0.02
B = np.array([-0.16, 0.0, 0.16])
SHAPE = (len(F), len(A), len(B))
STATES = np.column_stack([v.ravel() for v in np.meshgrid(F, A, B, indexing="ij")])
CONTROLS = tuple(Trim(f, a) for f in range(-6, 7) for a in range(-5, 6))


def normal(sd_f, sd_a, nuisance):
    z = np.exp(-0.5 * ((F[:, None] / sd_f) ** 2 + (A / sd_a) ** 2))
    return (z[:, :, None] * np.array([nuisance / 2, 1 - nuisance, nuisance / 2]) / z.sum()).ravel()


INITIAL = normal(0.28, 0.018, 0.025)
JUMP = normal(1.5, 0.08, 0.15)


def predict(p):
    """One common transition per fixed batch: reflected diffusion with a jump component."""
    x = p.reshape(SHAPE)
    for axis, weight in enumerate((0.115, 0.10, 0.035)):
        y = np.moveaxis(x, axis, 0)
        z = y.copy()
        net = weight * (y[1:] - y[:-1])
        z[:-1] += net
        z[1:] -= net
        x = np.moveaxis(z, 0, axis)
    return 0.93 * x.ravel() + 0.07 * JUMP


def summary(p):
    mu = p @ STATES
    centered = STATES - mu
    sd = np.sqrt(p @ (centered**2))
    corr = float((p * centered[:, 0]) @ centered[:, 1] / max(sd[0] * sd[1], 1e-14))
    return {
        "mean": mu.tolist(),
        "sd": sd.tolist(),
        "correlation": corr,
        "map": STATES[np.argmax(p)].tolist(),
        "drift_bias_mass": float(p[STATES[:, 2] != 0].sum()),
    }


@lru_cache(maxsize=len(CONTROLS))
def model(trim):
    """Nominal observation and utility models. No scenario-specific parameter lookup."""
    d, g = trim.residual(STATES[::3, 0], STATES[::3, 1])
    observations = {}
    for key in PROBES:
        pop = response().probes[key](d, g)
        full = np.column_stack([pop, 1 - pop.sum(axis=1)])
        observations[key] = readout(full[:, None, :], B).ravel()
    ok = np.repeat(passes(response().metrics["nominal"](d, g)).astype(float), len(B))
    return observations, ok


@lru_cache(maxsize=240)
def binomial(probe, trim, n):
    """Rows are k=0,...,n. Columns are latent states."""
    p = model(trim)[0][probe]
    k = np.arange(n + 1)[:, None]
    log_choose = gammaln(n + 1) - gammaln(k + 1) - gammaln(n - k + 1)
    return np.exp(log_choose + xlogy(k, p) + xlogy(n - k, 1 - p))


def update(prior, probe, trim, n, k):
    if not 0 <= k <= n:
        raise ValueError("Impossible count")
    post = prior * binomial(probe, trim, n)[k]
    return post / post.sum()


def marginal(joint):
    """Sum out the three assignment hypotheses, retaining the signal pair."""
    return joint[..., 0::3] + joint[..., 1::3] + joint[..., 2::3]


def information(prior, likelihood):
    """Exact predicted Shannon information about detuning and gain, marginalizing bias.

    Each outcome counts once. The assignment nuisance is integrated conditionally
    at each signal pair, so learning bias alone does not inflate the objective.
    """
    return count_information(marginal(likelihood * prior))


def count_information(joint):
    prod = joint.sum(0) * joint.sum(1, keepdims=True)
    ratio = np.divide(joint, prod, out=np.ones_like(joint), where=prod > 0)
    return max(0.0, float(xlogy(joint, ratio).sum()))


def local_rates(p, trim, spec):
    """InstrumentZero linearized comparison at the posterior mean, for inspection."""
    mean = p @ STATES
    centered = STATES - mean
    cov = (centered.T * p) @ centered
    vectors, variances, times = [], [], []
    for probe in PROBES:

        def prob(z, probe=probe):
            d, g = trim.residual(z[0], z[1])
            return float(response().probability(probe, d, g, z[2]))

        h = np.eye(3) * 1e-5
        vectors.append([(prob(mean + v) - prob(mean - v)) / 2e-5 for v in h])
        r = prob(mean)
        variances.append(r * (1 - r) / spec.shots)
        times.append((ROUTE + probe_ns(probe, spec)) / 1e9)
    return dict(zip(PROBES, local_information(cov, vectors, variances, times).tolist()))
