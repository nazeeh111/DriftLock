"""Resonant controls. Time is in ns, complex envelopes in radians/ns."""

import numpy as np

DURATION = {"nominal": 20, "robust": 48}
# A symmetric finite impulse response with a 2 ns group delay.
FIR = np.array([1, 8, 28, 56, 70, 56, 28, 8, 1]) / 256
SKEW = np.array([3, 14, 30, 50, 62, 50, 30, 14, 3]) / 256
MAX_DRIVE = 0.72
NOMINAL = [1.5730378432315912, 0.5452501881841649]
ROBUST = [
    1.5354387021910383,
    11.566262364018026,
    -3.6574357315932526,
    9.0500933475759,
    1.2039571386907761,
    0.3461993346916427,
    -0.8771016849318777,
    0.5179165791990236,
    -1.471605842704269,
    -4.190724711746998,
    1.448678630217876,
    -3.429630542181804,
    5.548312969659244,
    -0.8172848456507936,
    -0.43916955385796325,
    -3.17742878345743,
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
