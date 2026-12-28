# Reproducing the experiments

Run the commands from a checkout. Everything except dependency installation works offline. Keep the generated outputs in a separate directory when comparing with the archived results.

## Installation

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[test,figures]'
python -m pytest -q
driftlock --version
```

The recorded environment used CPython 3.12.13, NumPy 2.3.5, SciPy 1.18.1, pytest 9.2.0, Matplotlib 3.11.2 and Hatchling 1.33.0 on Apple silicon. Node 24.14.0 was used for the optional JavaScript checks. The simulator uses no network or hardware. Independent linear algebra implementations may round floating-point reports differently. Replays require the same integer events, actions and counts. Rate forecasts allow a small absolute tolerance for converting numerical differences in nats to nats per second.

## Recount the supplied pair

```sh
mkdir -p work
driftlock replay examples/gradual.json --policies information value --out work/pair.json
driftlock verify work/pair.json
driftlock verify results/replay.json
```

Both runs see 102,846 requests over 2,304,000 ns. In the shipped example the information policy qualifies 55,427 and the work policy qualifies 67,901. Divide each by 0.002304 s. Use the following separate arithmetic check on the replay.

```python
import json
with open("work/pair.json") as stream:
    pair = json.load(stream)
spec = pair["tape"]["demand"]
elapsed = len(spec["requests"]) * spec["batch_ns"] * 1e-9
assert len({r["tape_id"] for r in pair["runs"]}) == 1
for r in pair["runs"]:
    accepted = sum(b["served"] - b["rejected"] for b in r["batches"])
    assert accepted == r["totals"]["qualified"]
    print(r["policy"], round(accepted / elapsed, 2))
```

The arithmetic check trusts the batch rejection counts. The verifier additionally regenerates the shot outcomes and schedules, checks frequency and clock continuity, and recomputes every gate from its service time. It checks common inputs for consistency and provides no external attestation of who supplied a tape.

## Inspect and change decisions

```sh
driftlock timeline work/timeline.html --tape examples/gradual.json
driftlock demo --out work/recovery.json
driftlock verify work/recovery.json
driftlock replay examples/gradual.json --policies information --edits examples/hold.json --out work/hold.json
driftlock replay examples/gradual.json --policies information --edits examples/correct.json --out work/correct.json
```

Open the HTML file directly. The browser view uses one-based labels. JSON uses zero-based indices. **Copy B to A** freezes the current interpretation as the reference. Clicking **Branch B here** applies the selected diagnostic or response to B. Changes are recomputed against the same absolute drift. Further edits build on the branch. Use **Undo** to back up, **Export replay** to save and **Import** to resume. Changing experiment settings and running a new comparison clears the old branches. A check can be uncertain and work can continue.

The standalone editor includes the current shot seed and the recovery example. It can change timing, demand, knots or policies within the bundled stream capacity. To use a different seed, export a new timeline from that path. For arbitrary generated seeds run `driftlock serve` and visit the printed loopback address. Only the local server version needs an active Python process. The local server accepts JSON and serves three fixed UI resources. The standalone version reimplements inference and scoring in JavaScript from spline coefficients, state grids and uniform random numbers exported by Python. No remote script or font is used.

The recovery example uses development seed 5, three 240 μs batches, 88 shots per diagnostic and 40 per check. It starts with a forced five-pulse test and hold. The next Ramsey probe is selected by information rate. The two recorded explanations differ only in the sign of a 1.05 MHz offset at 4% gain error. These are illustrative likelihoods within a larger joint model. The posterior includes readout uncertainty. Only the second decision differs between the branches. The last batch continues work.

[Branch file syntax and limits](branching.md) describe the editable fields and controls.

## Full paired study

```sh
driftlock study main --jobs 3 --out work/study --cache work/cache
driftlock study map --jobs 3 --out work/study --cache work/cache
python scripts/audit.py
```

Use `--count 2` for a smoke test. Use `--jobs 1` on constrained hosts. The optional checkpoints contain input and implementation digests and are validated before reuse. Compare the six regenerated CSVs with the corresponding files under [results](../results/). The supplied audit independently checks the archived input identifiers, request and time balances, treatment labels, win/loss counts and all main and map intervals. It reconstructs the bootstrap from integer sample indices. The study uses count weights. The same seed is intentionally reused across regimes. A map seed is a different draw from a main-study seed.

```sh
python scripts/check_recovery.py --jobs 3 --out work/study
python scripts/load_sweep.py --jobs 3 --out work/study
python -m driftlock.validation work/numerics.json
python -m driftlock.validation --rescore --scratch work/grids work/rescore.json
python scripts/sensitivity.py --grid work/grids/rescore4.npz --out work/study
python scripts/experiment.py --step 0.02 --out work/experiment.json
python scripts/experiment.py --step 0.01 --out work/experiment-fine.json
```

The first script checks each supplemental posterior analysis against the claimed primary throughput. The second changes the order book only. The independent solver uses a fixed reference frame and six cardinal inputs. Rescoring changes the channel model on a frozen schedule. The four-level replay also regenerates the observations and actions. The anharmonicity sweep changes only that parameter at the same limits.

## Pulse and grid reproduction

The wheel ships the numerical coefficients in `pulses.py` and a solved response grid. The exact replay uses those coefficients, including all printed digits. Regenerating a numerical optimum can lead to a different local minimum on another platform. To inspect the design or solve the grid independently run

```sh
python scripts/design.py --starts 6
python scripts/inspect_pulses.py
python -c 'from driftlock.response import build_tables; build_tables("work/responses.npz")'
```

The retained robust waveform was the sixth start, index 5, using random seed 3539, at most 550 L-BFGS-B iterations and a 0.375 ns design mesh. The nominal fit used 0.125 ns. The objective uses the rotating-wave propagator and exact derivatives of the matrix exponential through divided differences. The service solver adds dissipation and uses 0.125 ns. The design command prints candidates and does not replace the installed pulse. The independent comparison below checks arrays rather than the ZIP container.

```python
import numpy as np
from driftlock.response import TABLE
with np.load(TABLE) as shipped, np.load("work/responses.npz") as solved:
    assert set(shipped) == set(solved)
    for key in shipped:
        if key == "fingerprint":
            assert shipped[key].item() == solved[key].item()
        else:
            np.testing.assert_allclose(shipped[key], solved[key], rtol=1e-8, atol=2e-11)
```

## UI and manuscript checks

```sh
node scripts/check_ui.mjs results/timeline.html
node scripts/check_portable.mjs results/timeline.html work/portable.json
python -c 'import json; from driftlock.workbench import recount; print([recount(pair) for pair in json.load(open("work/portable.json"))])'
python scripts/report.py
python scripts/bundle.py
mkdir -p work/submission
unzip -o paper/source.zip -d work/submission
cd work/submission
tectonic main.tex
```

The UI test uses DOM doubles. The numerical test runs six pairs with the embedded JavaScript engine and the last command in that group reruns them in Python. Report and bundle generation intentionally refresh the figures, summary and source archive. The article compiles from three files at the root of the ZIP. The archive excludes the compiled PDF, logs and machine paths. Author names, affiliations and any required submission declarations are left to the submitting authors.
