# DriftLock

**When does stopping for calibration return more usable gates?** DriftLock replays a drifting three-level transmon on a shared simulated device clock. It counts requested X(π/2) rotations that meet both quality limits before their batch deadline.

[Editable timeline](results/timeline.html) · [Paired results](results/summary.md) · [Break-even map](results/break-even.png) · [Paper](paper/manuscript.pdf) · [LaTeX bundle](paper/source.zip) · [Reproduction guide](docs/reproduction.md)

Download the [standalone HTML](results/timeline.html) and open it in a browser. It runs locally. Select **Load recovery example** to see the same evidence lead to holding in A and a bounded change in B. Use **Copy B to A**, select a batch and choose **Branch B here** to try another decision. The path, demand, waits and responses are editable. Export a replay to check it in Python.

![Paired differences in qualifying gate throughput on five drift regimes](results/paired.png)

## What changed in simulation

On 64 held-out gradual-drift paths, the expected-work policy gained **14.37 million qualifying gates per simulated second** over the fixed nominal pulse. The paired 95% interval was 12.94 to 15.82 million. The comparison reversed on quiet paths. The abrupt-drift interval included zero.

| Drift | Nominal | Robust | Information rate | Expected work | Work minus nominal, paired 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Quiet | 42.19 | 20.83 | 33.52 | 40.63 | −1.57 [−1.87, −1.30] |
| Gradual | 16.71 | 20.62 | 28.26 | 31.08 | +14.37 [12.94, 15.82] |
| Abrupt | 25.08 | 20.10 | 22.74 | 23.93 | −1.15 [−2.60, 0.26] |
| Readout shift | 42.19 | 20.83 | 33.17 | 40.17 | −2.02 [−2.53, −1.60] |
| Model mismatch | 14.44 | 0.00 | 24.52 | 27.00 | +12.57 [11.04, 14.11] |

All rates are millions of qualifying gates per simulated second. Subtractions precede rounding. These results use accelerated synthetic drift, an assumed timing budget and high demand. On 32 additional gradual paths at one-third demand, the robust pulse led expected work by about 535,000 gates/s.

Comparing **work** with **information** changes two things. Work can choose a different probe and can continue serving requests instead. Once information can also skip a probe using the same forecast, every work-minus-gated interval spans zero. The experiment leaves the advantage of probe ranking alone unresolved.

## Install and replay

Use Python 3.10 or later. From a checkout run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[test]'
driftlock replay examples/gradual.json --policies information value --out pair.json
driftlock verify pair.json
python -m pytest -q
```

The included development example has 102,846 requests and a 2.304 ms horizon. Information qualifies 55,427 and work qualifies 67,901. Divide by 0.002304 seconds to get 24,056,858 and 29,470,920 qualifying gates/s, respectively. The verifier reruns the schedules, checks phases and clock charges, and recomputes every served gate from its actual time. The [reference ledger](results/replay.json) is included.

```sh
driftlock generate path.json --regime abrupt --seed 121 --extra-ns 400
driftlock timeline timeline.html --tape path.json
driftlock demo --out recovery.json
driftlock verify recovery.json
driftlock study main --out work/main --count 2
```

The local server is optional. Run `driftlock serve` to generate arbitrary seeds in a browser and open the printed loopback address. Each standalone file embeds a fixed shot seed and the recovery example. See [how to replay, edit and recompute the full study](docs/reproduction.md).

## What counts

- Every batch receives the same requests and deadline under every policy. Drift is a continuous function of absolute device time. Random shot uniforms are addressed by boundary, probe and role.
- A gate qualifies when its leakage-inclusive mean infidelity is at most **0.15%** and mean leakage is at most **50 parts per million**. Missed requests expired unserved. Rejected gates were served but failed a limit.
- A filtered drive controls a dissipative oscillator. Frequency changes preserve the integrated logical phase. The controller infers detuning, drive gain and a readout nuisance jointly. Only the simulator uses hidden values to produce counts and score service.
- Resets, probe pulses, waits, readout, decisions, bounded changes, settling, recovery checks and unused capacity all consume the same clock. No diagnostic earns work credit.
- The score describes individual channels on computational inputs. It does not predict the success of a long circuit or a hardware queue.

## Policies

| CLI name | Scheduling rule |
| --- | --- |
| `nominal` | Fixed 20 ns derivative-corrected pulse |
| `robust` | Fixed 48 ns pulse optimized over drive and frequency offsets |
| `periodic` | Two probes every fourth batch, then a posterior mean correction |
| `point` | Information-rate probe, then a posterior mean correction |
| `information` | Maximize expected information about detuning and gain per diagnostic second |
| `gated` | Decline the information-rate probe if the work forecast favors continuing |
| `value` | Choose continued service or a probe by expected qualifying requests |

The final three use the same inference, cost schedule, legal moves and post-probe choice. Only fresh measurements authorize a change. Every change includes two new check blocks. A supported check remains fallible. See the [evaluation protocol](docs/protocol.md), [results with paired uncertainty](results/summary.md) and [model and experimental checks](docs/evidence.md).

## Reuse and scope

The [component notes](licenses/README.md) identify the source revisions and adaptations from QLOOM, QubitGuard and InstrumentZero. The [Apache 2.0 license](LICENSE) covers this project, with the included upstream notices. No device interface, private captures or third-party checkpoints are distributed.
