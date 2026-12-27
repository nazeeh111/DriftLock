"""A serial instrument. All durations are integer ns, including unused capacity."""

from dataclasses import dataclass
from math import tau

from .physics import PROBES

RESET = 380
READOUT = 360
ROUTE = 1600
UPDATE = 1200
PROGRAM = 880
SETTLE = 1200
OBSERVE = 900
CHECKS = ("train", "ramsey+")
# One frequency step is 350 kHz = 7/20000 cycles/ns.
TURN = 20000


@dataclass(frozen=True, order=True)
class Trim:
    f: int = 0
    a: int = 0

    def __post_init__(self):
        if type(self.f) is not int or type(self.a) is not int or abs(self.f) > 6 or abs(self.a) > 5:
            raise ValueError("Trim out of range")

    @property
    def mhz(self):
        return 0.35 * self.f

    @property
    def gain(self):
        return 1 / (1 + 0.02 * self.a)

    def reachable(self, other):
        return abs(self.f - other.f) <= 2 and abs(self.a - other.a) <= 2

    def residual(self, d, g):
        return d - self.mhz, (1 + g) * self.gain


def shot_ns(probe, demand):
    return RESET + PROBES[probe] + READOUT + demand.extra_ns


def probe_ns(probe, demand):
    return demand.shots * shot_ns(probe, demand) + UPDATE


def intervention_ns(demand):
    return PROGRAM + SETTLE + sum(demand.check_shots * shot_ns(p, demand) for p in CHECKS) + OBSERVE


class Clock:
    """The logical X axis rides the integrated carrier, including unserved time.

    An NCO specified by absolute time and frequency requires an intercept update
    at every retune. The reference oscillator's common rotation is factored out.
    """

    def __init__(self, demand):
        self.spec = demand
        self.t = 0
        self.phase = 0
        self.intercept = 0
        self.trim = Trim()
        self.events = []

    @property
    def radians(self):
        return tau * self.phase / TURN

    def tick(self, batch, kind, length, **fields):
        if type(length) is not int or length < 0:
            raise ValueError("Clock requires nonnegative integer ns")
        end = self.t + length
        if self.t < batch * self.spec.batch_ns or end > (batch + 1) * self.spec.batch_ns:
            raise ValueError("Operation crosses a request deadline")
        event = dict(
            batch=batch,
            kind=kind,
            start=self.t,
            end=end,
            trim=[self.trim.f, self.trim.a],
            phase=self.phase,
            intercept=self.intercept,
            **fields,
        )
        self.phase = (self.phase + 7 * self.trim.f * length) % TURN
        event["phase_end"] = self.phase
        self.events.append(event)
        self.t = end
        return event

    def retune(self, batch, new):
        if not self.trim.reachable(new) or self.trim == new:
            raise ValueError("Requested control violates the step bound or does nothing")
        self.tick(batch, "program", PROGRAM, to=[new.f, new.a])
        self.trim = new
        self.intercept = (self.phase - self.t * new.f * 7) % TURN
        self.tick(batch, "settle", SETTLE)
