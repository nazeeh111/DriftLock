"""Open Duffing oscillator in the continuous carrier frame, with row-vectorized states.

The fast solver composes exact unitary and dissipative channels symmetrically.
No projection or population renormalization between steps, pulses or probes.
"""

from dataclasses import dataclass
from functools import lru_cache
from math import pi

import numpy as np
from scipy.linalg import expm

from .pulses import DURATION, envelope
from .reuse import rotation


@dataclass(frozen=True)
class Device:
    levels: int = 3
    alpha_mhz: float = -230.0
    t1_ns: float = 38_000
    tphi_ns: float = 58_000
    skew: bool = False

    def __post_init__(self):
        if self.levels < 3 or min(self.t1_ns, self.tphi_ns) <= 0:
            raise ValueError("Need at least three levels and positive coherence times")


STANDARD = Device()
MISMATCH = Device(alpha_mhz=-205, t1_ns=24_000, tphi_ns=25_000, skew=True)
TARGET = rotation("x", pi / 2)
MHZ = 2 * pi / 1000


def _tensor(a, b):
    return (a[..., :, None, :, None] * b[..., None, :, None, :]).reshape(
        a.shape[:-2] + (a.shape[-1] ** 2,) * 2
    )


@lru_cache(maxsize=128)
def damping(device, duration, include_kerr=False):
    """Exact oscillator loss plus number dephasing for an undriven interval."""
    n = np.arange(device.levels)
    a = np.diag(np.sqrt(n[1:]), 1)
    out = _tensor(a, a) / device.t1_ns
    rates = (n[:, None] + n) / (2 * device.t1_ns) + (n[:, None] - n) ** 2 / device.tphi_ns
    if include_kerr:
        kerr = MHZ * device.alpha_mhz * n * (n - 1) / 2
        rates = rates + 1j * (kerr[:, None] - kerr)
    return expm(duration * (out - np.diag(rates.ravel())))


def channel_samples(samples, dt, detuning, gain, device=STANDARD):
    """Broadcast detuning (MHz) and multiplicative gain over complete channels."""
    d, g = np.broadcast_arrays(detuning, gain)
    n = np.arange(device.levels)
    a = np.diag(np.sqrt(n[1:]), 1)
    diag = MHZ * (d[..., None] * n + device.alpha_mhz * n * (n - 1) / 2)
    static = diag[..., None] * np.eye(len(n))
    half = damping(device, float(dt) / 2)
    full = half @ half
    result = half
    for k, z in enumerate(samples):
        h = static + 0.5 * g[..., None, None] * (z * a.T + z.conjugate() * a)
        w, v = np.linalg.eigh(h)
        u = (v * np.exp(-1j * dt * w)[..., None, :]) @ v.conj().swapaxes(-1, -2)
        result = _tensor(u, u.conj()) @ result
        result = (half if k == len(samples) - 1 else full) @ result
    return result


def channel(pulse="nominal", detuning=0.0, gain=1.0, device=STANDARD, dt=0.125):
    """Midpoint propagation. dt specifies the maximum step in ns."""
    if dt <= 0:
        raise ValueError("dt must be positive")
    steps = int(np.ceil(DURATION[pulse] / dt))
    dt = DURATION[pulse] / steps
    z = envelope(pulse, (np.arange(steps) + 0.5) * dt, device.skew)
    return channel_samples(z, dt, detuning, gain, device)


def channel_metrics(c):
    """Exact Haar mean infidelity (lost trace counts as error) and mean leakage."""
    n = int(np.sqrt(c.shape[-1]))
    # E_kl,ij for i,j,k,l in the computational subspace
    e = c.reshape(c.shape[:-2] + (n, n, n, n))[..., :2, :2, :2, :2]
    trace = np.einsum("...kkii->...", e).real
    ent = np.einsum("ki,...klij,lj->...", TARGET.conj(), e, TARGET).real
    return np.stack((1 - (trace + ent) / 6, 1 - trace / 2), axis=-1)


def phase_channel(c, angle):
    """Rotate the complex envelope, i.e. conjugate a channel by exp(i angle n)."""
    n = np.arange(int(np.sqrt(c.shape[-1])))
    r = np.exp(1j * angle * (n[:, None] - n)).ravel()
    return c * r[:, None] * r.conj()[None, :]


def free(detuning, duration, device=STANDARD):
    n = np.arange(device.levels)
    freq = np.asarray(detuning)[..., None] * n
    u = np.exp(-1j * MHZ * duration * freq)
    diag = (u[..., :, None] * u.conj()[..., None, :]).reshape(u.shape[:-1] + (-1,))
    return diag[..., None] * damping(device, duration, include_kerr=True)


# Probe durations exclude readout and reset, which are explicit clock charges.
# The final pair has opposite analysis phases. Reference tests preparation/readout.
PROBES = {"short": 20, "train": 100, "ramsey+": 112, "ramsey-": 112, "reference": 0}


def probe_populations(c, detuning, device=STANDARD):
    """Population vectors following imperfect reset and physical pulse sequences."""
    n = device.levels
    base = np.zeros((n, n))
    base[0, 0], base[1, 1] = (0.965, 0.035) if device.skew else (0.982, 0.018)
    start = np.broadcast_to(base.ravel(), c.shape[:-1])[..., None]
    short = c @ start
    train = short
    for _ in range(4):
        train = c @ train
    after_wait = free(detuning, 72, device) @ short
    plus = phase_channel(c, pi / 2) @ after_wait
    minus = phase_channel(c, -pi / 2) @ after_wait
    return np.stack(
        [state[..., :: n + 1, 0].real for state in (short, train, plus, minus, start)], axis=-2
    )


def readout(populations, bias=0.0):
    """P(bright). Assignment errors include misclassified leakage population."""
    probs = np.asarray(populations)
    coeff = np.array([0.045, 0.935] + [0.76] * (probs.shape[-1] - 2))
    offset = np.array([0.30, 0.75] + [0.55] * (probs.shape[-1] - 2))
    w = np.clip(coeff + np.asarray(bias)[..., None] * offset, 0.004, 0.996)
    return np.sum(probs * w, axis=-1)
