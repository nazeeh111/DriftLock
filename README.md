# DriftLock

How many requested X(π/2) rotations satisfy both a gate-error limit and a
leakage limit before the next deadline? DriftLock replays the same continuous
transmon drift and order book for each controller and counts qualifying gates
per **simulated device second**. It has no hardware interface.

## Install and replay

Use Python 3.10 or later in a virtual environment. From this checkout run

```sh
python -m pip install '.[test]'
driftlock generate path.json --regime gradual --seed 17
driftlock replay path.json --policies information value --out pair.json
driftlock verify pair.json
python -m pytest -q
```

The last simulation command reruns both controllers from the archived input,
checks integer clock charges, and recomputes throughput from the work events.
No online service or accelerator is needed after installation.

The denominator includes all 16 batches by default, even during resets,
diagnostics, decisions, changes, checks and idle slack. Each batch gets its own
request count and deadline. An unfinished request expires. A served request is
rejected if its leakage-inclusive mean infidelity exceeds 0.0015 or its mean
population outside the qubit subspace exceeds 0.00005. Both limits are inclusive.
Each request tests a gate channel on computational inputs. This does not
estimate fidelity for a long circuit with accumulated leakage.

## Compare scheduling rules

```sh
driftlock generate stress.json --regime abrupt --seed 121 --extra-ns 400
driftlock replay stress.json --policies nominal robust periodic point information gated value --out replay.json
```

| Policy | Service and calibration rule |
| --- | --- |
| nominal | Fixed 20 ns derivative-corrected rotation |
| robust | Fixed 48 ns pulse optimized on detuning and drive gain ensembles |
| periodic | Two fixed diagnostics every fourth batch, then a posterior mean correction |
| point | Information-rate probe, then a posterior mean correction |
| information | Highest predicted information per diagnostic second, then a bounded work-maximizing choice |
| gated | Take that information-rate probe only if its expected return exceeds continuing work |
| value | Choose continued service or the probe with the highest expected count of qualifying gates |

The last three rules see the same finite-shot likelihood, transition model,
diagnostics, durations and allowed trims. Each change requires a fresh probe and
two new verification blocks. The controller never sees a trajectory label,
future shot outcomes, true device parameters or scored errors. The simulator
uses the hidden path for generating observations and for final scoring.

## Edit a branch

The tape is JSON. Each knot lists device time in ns, detuning in MHz, fractional
gain error and readout bias. Adjacent knots are linearly interpolated. Edit the
request counts or knots before replay to change the common experiment. To branch
one controller instead, put this in `edits.json`

```json
{"information":{"6":{"probe":"train","apply":"hold"}}}
```

```sh
driftlock replay path.json --edits edits.json --out fork.json
driftlock verify fork.json
```

Batch indices start at zero. Probe choices are `auto`, `continue`, `train`,
`short`, `ramsey+`, `ramsey-` and `reference`. Choose `auto`, `hold`,
`correct` (the best feasible nonzero move), or a pair of absolute trim indices
such as `[1,-1]`. One frequency step is 0.35 MHz. Amplitude index a sets the
drive multiplier to 1/(1 + 0.02a). At most two steps on either axis can change
per batch. The controller rejects infeasible moves.

## Scope and provenance

All workloads and device behavior are synthetic stress tests. The given costs
are assumptions in device time. Host runtime is separate. Offline pulses and
the response grid are provided so a replay can run directly. See
[component provenance and licenses](licenses/README.md) for the adaptations
from QLOOM, QubitGuard and InstrumentZero.
