"""Resonant controls. Time is in ns, complex envelopes in radians/ns."""

import numpy as np

DURATION = {"nominal": 20, "robust": 48}
# A symmetric finite impulse response with a 2 ns group delay.
FIR = np.array([1, 8, 28, 56, 70, 56, 28, 8, 1]) / 256
SKEW = np.array([3, 14, 30, 50, 62, 50, 30, 14, 3]) / 256
MAX_DRIVE = 0.72
NOMINAL = [1.5730378432315912, 0.5452501881841649]
# Sixth fixed-seed start of the joint three- and four-level ensemble design.
ROBUST = [
    -6.5684650919487195,
    0.9873962709283887,
    -3.1095862193542065,
    3.4695213922684713,
    -1.8424448153505486,
    -3.199583935666548,
    0.9054510483664602,
    -0.7597229819803664,
    2.904540567618863,
    1.5309378484072083,
    3.6832149009666115,
    6.51488880540398,
    3.2492588701695633,
    -2.012432195484955,
    -0.45710235280214456,
    -1.1208659331622364,
]


def basis(name, times, mismatch=False):
    """Return the filtered complex design matrix. FIR tails fit inside the slot."""
    t = np.asarray(times)[..., None] - np.arange(9) * 0.5
    length = DURATION[name] - 4
    x = np.clip(t / length, 0, 1)
    weights = SKEW if mismatch else FIR
    if name == "nominal":
        w = 2 * np.pi / length
        return np.stack(
            [
                (1 - np.cos(2 * np.pi * x)) @ weights / length,
                1j * w * (np.sin(2 * np.pi * x) @ weights) / length,
            ],
            axis=-1,
        )
    # Smooth controls vanish at both ends. Scale the coefficients in radians.
    q = np.pi * x[..., None]
    modes = np.sin(q * np.arange(1, 9)) * np.sin(q)
    b = np.einsum("...kn,k->...n", modes, weights) * 2 / length
    return np.concatenate([b, 1j * b], axis=-1)


def envelope(name, times, mismatch=False):
    return basis(name, times, mismatch) @ (NOMINAL if name == "nominal" else ROBUST)
