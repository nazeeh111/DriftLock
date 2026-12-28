"""Exogenous inputs. All paths are continuous functions of absolute device time."""

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

REGIMES = ("quiet", "gradual", "abrupt", "readout", "mismatch")


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


@dataclass(frozen=True)
class Demand:
    requests: tuple[int, ...]
    batch_ns: int = 144_000
    extra_ns: int = 180
    shots: int = 40
    check_shots: int = 12

    def __post_init__(self):
        if not 1 <= len(self.requests) <= 256:
            raise ValueError("Supply 1 to 256 batches")
        for x, lo, hi in (
            (self.batch_ns, 10000, 500000),
            (self.extra_ns, 0, 20000),
            (self.shots, 1, 128),
            (self.check_shots, 1, 64),
        ):
            if type(x) is not int or not lo <= x <= hi:
                raise ValueError(f"Invalid timing or shot setting {x}, expected {lo}..{hi}")
        if any(type(r) is not int or not 0 <= r <= 100_000 for r in self.requests):
            raise ValueError("Expected nonnegative integer demand up to 100000 per batch")

    @property
    def horizon(self):
        return self.batch_ns * len(self.requests)


@dataclass(frozen=True)
class Tape:
    """A shareable trajectory, unknown to the scheduler. Columns are ns, MHz, gain error, bias."""

    demand: Demand
    seed: int
    knots: tuple[tuple[float, float, float, float], ...]
    mismatch: bool = False

    def __post_init__(self):
        if (
            type(self.seed) is not int
            or not 0 <= self.seed < 2**32
            or type(self.mismatch) is not bool
        ):
            raise ValueError("Expected a uint32 shot seed and boolean mismatch switch")
        if any(type(v) not in (int, float) for row in self.knots for v in row):
            raise ValueError("Knot entries must be numbers")
        x = np.asarray(self.knots, dtype=float)
        if x.ndim != 2 or x.shape[1] != 4 or len(x) < 2 or not np.isfinite(x).all():
            raise ValueError(
                "Need finite rows of [time_ns, detuning_MHz, gain_error, readout_bias]"
            )
        if x[0, 0] != 0 or x[-1, 0] != self.demand.horizon or (np.diff(x[:, 0]) <= 0).any():
            raise ValueError("Knots must span the whole horizon in strictly increasing order")
        if (abs(x[:, 1:]) > [2.8, 0.14, 0.20]).any():
            raise ValueError("Knot exceeds +/- 2.8 MHz, 0.14 gain error or 0.20 readout bias")

        # A browser round trip can serialize 0.0 as 0. Normalize both before hashing.
        object.__setattr__(self, "knots", tuple(map(tuple, x.tolist())))

    def at(self, times):
        t, d, g, b = np.asarray(self.knots).T
        if np.any(np.asarray(times) < 0) or np.any(np.asarray(times) > t[-1]):
            raise ValueError("Extrapolation would move outside the device clock")
        return tuple(np.interp(times, t, col) for col in (d, g, b))

    @property
    def identity(self):
        return digest(asdict(self))

    @property
    def path_id(self):
        return digest([self.seed, self.knots, self.mismatch])

    def save(self, filename):
        Path(filename).write_text(json.dumps(asdict(self), indent=2, allow_nan=False) + "\n")

    @classmethod
    def from_dict(cls, data):
        d = dict(data)
        spec = dict(d.pop("demand"))
        spec["requests"] = tuple(spec["requests"])
        knots = tuple(tuple(row) for row in d.pop("knots"))
        return cls(Demand(**spec), knots=knots, **d)

    @classmethod
    def load(cls, filename):
        return cls.from_dict(json.loads(Path(filename).read_text()))


def generate(regime="gradual", seed=17, scale=1.0, extra_ns=180, batches=16):
    """One exogenous random field per seed. Costs never enter its construction."""
    if regime not in REGIMES or not math.isfinite(scale) or not 0 <= scale <= 2.5:
        raise ValueError("Invalid regime or scale (0..2.5)")
    if not 1 <= batches <= 256:
        raise ValueError("Expected 1 to 256 batches")
    demand_rng, path_rng = map(np.random.default_rng, np.random.SeedSequence(seed).spawn(2))
    requests = tuple(int(x) for x in demand_rng.integers(4200, 8101, batches))
    demand = Demand(requests, extra_ns=extra_ns)
    # Abrupt events are finite ramps. Knots for them are independent of service.
    u, v = path_rng.uniform([0.20, 0.60], [0.40, 0.81])
    times = np.unique(np.r_[np.linspace(0, 1, batches * 3 + 1), u, u + 0.004, v, v + 0.004])
    signs = path_rng.choice([-1, 1], 2)
    amplitude = signs * path_rng.uniform([1.1, 0.055], [2.2, 0.120])
    phase = path_rng.uniform(-np.pi, np.pi, 2)
    offset = path_rng.normal(0, [0.06, 0.004], 2)
    walk = np.cumsum(path_rng.normal(0, [0.021, 0.0014], (len(times), 2)), axis=0)
    wave = np.sin(times[:, None] * 2 * np.pi + phase) * [0.10, 0.005]
    x = offset + walk + wave
    shift = np.clip((times - u) / 0.004, 0, 1) - np.clip((times - v) / 0.004, 0, 1)
    if regime in ("gradual", "mismatch"):
        x += amplitude * (times[:, None] + 0.10 * np.sin(4 * np.pi * times[:, None] + phase))
    if regime == "abrupt":
        x += amplitude * shift[:, None]
    bias = path_rng.normal(0, 0.004, len(times))
    if regime == "readout":
        bias += path_rng.choice([-1, 1]) * 0.17 * shift
    x = np.clip(scale * x, [-2.8, -0.14], [2.8, 0.14])
    knots = np.column_stack((times * demand.horizon, x, bias)).tolist()
    return Tape(demand, seed, tuple(map(tuple, knots)), regime == "mismatch")
