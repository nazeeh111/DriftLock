import numpy as np
import pytest

from driftlock.clock import TURN, Clock, Trim
from driftlock.physics import (
    MISMATCH,
    STANDARD,
    TARGET,
    Device,
    channel,
    channel_metrics,
    damping,
    free,
    probe_populations,
    readout,
)
from driftlock.pulses import DURATION, MAX_DRIVE, envelope
from driftlock.response import ERROR_LIMIT, LEAK_LIMIT, passes, response
from driftlock.scenario import Demand


def test_leakage_counts_as_error():
    # An erasure channel which always maps computational inputs to |2>.
    c = np.zeros((9, 9))
    c[8, ::4] = 1
    np.testing.assert_allclose(channel_metrics(c), [1, 1])
    # The target unitary, extended by identity.
    u = np.eye(3, dtype=complex)
    u[:2, :2] = TARGET
    np.testing.assert_allclose(channel_metrics(np.kron(u, u.conj())), [0, 0], atol=1e-14)
    assert passes(np.array([ERROR_LIMIT, LEAK_LIMIT]))
    assert not passes(np.array([0, LEAK_LIMIT * 1.001]))
    assert not passes(np.array([ERROR_LIMIT * 1.001, 0]))


@pytest.mark.parametrize("device", [STANDARD, MISMATCH])
@pytest.mark.parametrize("pulse", list(DURATION))
def test_surface_and_channels(device, pulse):
    d = np.array([-2.17, 0.21, 0.73])
    gain = np.array([1.12, 0.99, 0.87])
    c = channel(pulse, d, gain, device)
    np.testing.assert_allclose(
        c[:, ::4, :].sum(axis=1), np.tile(np.eye(3).ravel(), (3, 1)), atol=1e-11
    )
    j = c.reshape(-1, 3, 3, 3, 3).transpose(0, 1, 3, 2, 4).reshape(-1, 9, 9)
    assert np.linalg.eigvalsh(j).min() > -1e-12
    plant = response(device.skew)
    np.testing.assert_allclose(plant.metrics[pulse](d, gain), channel_metrics(c), atol=2e-9)
    if pulse == "nominal":
        pops = probe_populations(c, d, device)
        np.testing.assert_allclose(pops.sum(-1), 1, atol=1e-12)
        for i, q in enumerate(plant.probes):
            np.testing.assert_allclose(
                plant.probability(q, d, gain, -0.12), readout(pops[:, i], -0.12), atol=2e-7
            )
    samples = envelope(pulse, np.linspace(0, DURATION[pulse], 4001), device.skew)
    assert abs(samples).max() * 1.28 <= MAX_DRIVE
    np.testing.assert_allclose(samples[[0, -1]], 0, atol=1e-14)


def test_relaxation_and_dephasing():
    dev = Device(t1_ns=1000, tphi_ns=3000)
    p = damping(dev, 1000)
    assert p[4, 4] == pytest.approx(np.exp(-1))
    assert p[1, 1] == pytest.approx(np.exp(-0.5 - 1 / 3))
    np.testing.assert_allclose(free(1, 7, dev) @ free(1, 23, dev), free(1, 30, dev), atol=1e-12)


def test_frequency_switch_never_resets_clock():
    clock = Clock(Demand((3000,)))
    clock.tick(0, "idle", 131)
    clock.retune(0, Trim(2, 1))
    clock.tick(0, "idle", 555)
    clock.retune(0, Trim(1, -1))
    clock.tick(0, "idle", 777)
    for previous, e in zip(clock.events, clock.events[1:]):
        assert previous["phase_end"] == e["phase"]
        assert e["phase"] == (e["intercept"] + 7 * e["trim"][0] * e["start"]) % TURN
    assert clock.intercept and clock.phase
    with pytest.raises(ValueError):
        clock.retune(0, Trim(5, 0))
