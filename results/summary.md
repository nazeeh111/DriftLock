# Simulation results

Each row summarizes 64 matched trajectories of 2.304 ms. Brackets give pointwise 95% percentile intervals from 4,000 bootstrap resamples of whole trajectories. All rates use the entire simulated device clock. Each comparison subtracts the second policy from the first on the same path. Positive throughput differences favor the first policy. Negative time and error differences favor the first policy.

## Qualifying gates per simulated second

Values are in millions. Work chooses a probe or continued service by expected qualifying requests. Gated skips the information-maximizing probe if the forecast favors continued service.

| Regime | Nominal | Robust | Periodic | Point | Information | Gated | Work |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Quiet | 42.19 | 20.83 | 35.02 | 30.13 | 33.52 | 40.86 | 40.63 |
| Gradual | 16.71 | 20.62 | 27.51 | 26.76 | 28.26 | 30.84 | 31.08 |
| Abrupt | 25.08 | 20.10 | 17.92 | 21.13 | 22.74 | 23.08 | 23.93 |
| Readout shift | 42.19 | 20.83 | 34.56 | 29.50 | 33.17 | 40.23 | 40.17 |
| Mismatch | 14.44 | 0.00 | 22.69 | 24.69 | 24.52 | 26.89 | 27.00 |

![Paired differences for three comparators](paired.png)

## Paired throughput differences (millions/s)

| Regime | Work − nominal | Work − information | Work − gated |
| --- | ---: | ---: | ---: |
| Quiet | -1.57 [-1.87, -1.30] | 7.10 [6.67, 7.53] | -0.24 [-0.54, 0.03] |
| Gradual | 14.37 [12.94, 15.82] | 2.82 [1.40, 4.25] | 0.24 [-1.15, 1.62] |
| Abrupt | -1.15 [-2.60, 0.26] | 1.19 [0.04, 2.31] | 0.85 [-0.25, 1.98] |
| Readout shift | -2.02 [-2.53, -1.60] | 7.00 [6.35, 7.57] | -0.06 [-0.49, 0.46] |
| Mismatch | 12.57 [11.04, 14.11] | 2.49 [0.76, 4.21] | 0.12 [-1.36, 1.65] |

At the default cost, expected work increases useful throughput relative to the nominal pulse under gradual drift and the specified model mismatch. Quiet and shifted-readout paths lose throughput. The abrupt-path interval straddles zero. The comparison with gated information is unresolved in all five regimes. The data do not establish a general advantage for the probe ranking itself.

## How work changes service

These are paired differences for expected work minus information rate. Missed requests expire unserved. Rejected gates were served but failed at least one limit. Infidelity and leakage are per-served-gate averages in parts per million (ppm). Calibration includes probes, resets, readout, waits, control changes, settling and recovery. Downtime adds blocking decisions. The remaining idle time reflects unused capacity.

| Regime | Missed | Rejected | Qualified |
| --- | ---: | ---: | ---: |
| Quiet | -16631 [-17464, -15841] | 269 [-113, 790] | 16362 [15363, 17351] |
| Gradual | -16689 [-17597, -15801] | 10193 [6782, 13470] | 6496 [3217, 9789] |
| Abrupt | -15231 [-16376, -14115] | 12486 [9535, 15617] | 2746 [85, 5316] |
| Readout shift | -16499 [-17368, -15650] | 367 [-490, 1414] | 16132 [14640, 17452] |
| Mismatch | -16648 [-17632, -15678] | 10921 [6776, 15075] | 5727 [1754, 9689] |

| Regime | Infidelity (ppm) | Leakage (ppm) |
| --- | ---: | ---: |
| Quiet | 25.7 [-2.1, 52.3] | -0.009 [-0.018, 0.001] |
| Gradual | 196.1 [117.9, 274.3] | -0.011 [-0.024, 0.001] |
| Abrupt | 838.7 [616.4, 1061.2] | 0.009 [-0.007, 0.024] |
| Readout shift | 40.8 [12.2, 70.1] | 0.002 [-0.008, 0.012] |
| Mismatch | 202.2 [114.2, 287.8] | -0.059 [-0.096, -0.021] |

| Regime | Calibration (μs) | Downtime (μs) | Shots |
| --- | ---: | ---: | ---: |
| Quiet | -404.9 [-421.5, -389.2] | -416.7 [-433.8, -400.5] | -392.8 [-408.5, -377.9] |
| Gradual | -403.0 [-419.1, -386.7] | -414.8 [-431.3, -397.9] | -390.2 [-405.4, -374.9] |
| Abrupt | -369.2 [-393.2, -345.8] | -380.1 [-404.8, -355.9] | -354.8 [-377.8, -332.4] |
| Readout shift | -402.4 [-419.3, -386.2] | -414.2 [-431.6, -397.4] | -390.1 [-406.1, -374.9] |
| Mismatch | -402.0 [-419.8, -383.7] | -413.7 [-432.1, -394.8] | -389.4 [-406.2, -372.0] |

On gradual paths, fewer missed requests outweigh additional rejected gates. The higher rate comes with worse mean infidelity among served gates. Every change is followed by fresh measurements, which update the next decision. That evidence has a cost.

## Checking recovery

In the [posterior audit](recovery_check.csv), the work policy used 414 diagnostic blocks in gradual drift. The root mean squared error for detuning fell from 0.557 to 0.400 MHz. The gain error fell from 3.13 to 2.51 percentage points. These errors increased slightly on quiet and shifted-readout paths. Among the 120 supported changes under mismatch, 14 were followed by a failed first gate. The [trajectory totals](recovery_paths.csv) allow clustered resampling. A supported check is a model-based assessment.

## Correcting versus holding

Both branches use exactly the same information-policy history and diagnostic up to the batch 7 decision. One branch holds. The other takes the highest-scoring feasible nonzero trim, even when holding would be preferable. This estimates the effect of that intervention including the mandatory recovery check, conditional on this diagnostic schedule. Later decisions can differ.

| Regime | Change in batch 7 qualified | Change in full-path rate (millions/s) |
| --- | ---: | ---: |
| Quiet | -1363.1 [-1502.9, -1272.3] | -0.81 [-0.97, -0.64] |
| Gradual | -371.4 [-923.8, 206.5] | 0.21 [-0.58, 0.95] |
| Abrupt | 827.0 [445.9, 1248.7] | 1.13 [0.54, 1.67] |
| Readout shift | -1374.0 [-1565.3, -1204.6] | -0.58 [-0.78, -0.35] |
| Mismatch | 576.7 [-87.3, 1205.9] | 0.70 [-0.31, 1.77] |

## Break-even map

Each cell is the paired mean difference across 32 further seeds in millions of qualifying gates per second. Green means expected work gained service and orange means it lost service. An asterisk marks an interval containing zero. The dagger marks the row where no correction fits. The horizontal axis multiplies the gradual drift parameters before clipping at the supported range. The vertical axis adds a wait after each diagnostic or check shot. The sampled cells do not imply an interpolated boundary.

![Two paired break-even maps](break-even.png)

Against nominal, the sign flips between multipliers 0.25 and 0.50 for added waits from 0 to 1,100 ns in this grid. At 2,000 ns a 40-shot diagnostic plus a bounded change and its 24 check shots cannot fit in a 144 μs batch. All 224 paths at this cost had zero corrections under either active objective. The work policy pays 25.6 μs for choosing to continue. Its advantage over information at that cost is entirely from declining infeasible calibration attempts. At large drift and high costs, a longer static robust pulse can beat feedback.

## What changes at lighter loads

In a supplemental [load sweep](load_paths.csv) on 32 further gradual paths, keeping the same drift while dividing each batch request count by three changed the work-minus-robust comparison from +8.41 [6.02, 10.74] to −0.53 [−0.76, −0.32] million/s. At one-third demand even the largest batch fits the long pulse. See the [paired estimates for each load](load_paired.csv).

## When leakage is decisive

The independent leakage limit rejected no additional gates in the main runs or map. An exploratory [anharmonicity sweep](leakage_stress.csv) kept both thresholds fixed. Among 108 pulse and offset settings, leakage alone rejected 12 at three levels and one at each of four and five levels. In a [four-level closed-loop replay](four_level.csv) on eight gradual and eight mismatch paths, three of eight information schedules changed under mismatch. Larger models can change decisions even when the final sign of a paired mean is stable.

## Data and checks

* [Primary path rows](main_paths.csv), [absolute estimates](main_means.csv), [all paired intervals](main_paired.csv), [study manifest](main_manifest.json)
* [Map path rows](map_paths.csv), [absolute estimates](map_means.csv), [paired cells](map_paired.csv), [map manifest](map_manifest.json)
* [Selected recovery example](recovery.json), [solver comparisons](numerics.json), [rescored schedules](rescore.json), [experimental comparison](experiment.json)

The assignment shift and mismatch stress tests use assumed values. These simulated rates make no claim about a physical processor or a particular laboratory.
