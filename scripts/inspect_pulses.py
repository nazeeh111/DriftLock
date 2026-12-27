import numpy as np

from driftlock.physics import (
    MISMATCH,
    STANDARD,
    channel,
    channel_metrics,
    probe_populations,
    readout,
)
from driftlock.pulses import DURATION, envelope

np.set_printoptions(precision=7, suppress=True)
d = np.array([0, 0, 0, 0.2, 0.5, 0.8, 1, 1.5, 2, 0, 0, 0, 0, 0, -1.2, 1.2])
g = np.array([1, 1.01, 1.02, 1, 1, 1, 1, 1, 1, 1.03, 1.05, 1.08, 0.95, 0.92, 0.93, 1.07])
for dev in [STANDARD, MISMATCH]:
    for name in DURATION:
        c = channel(name, d, g, dev)
        m = channel_metrics(c)
        print(
            name,
            dev,
            "peak",
            abs(envelope(name, np.linspace(0, DURATION[name], 2001), dev.skew)).max(),
        )
        print(np.c_[d, g, m])
        if name == "nominal":
            print(readout(probe_populations(c, d, dev)))
