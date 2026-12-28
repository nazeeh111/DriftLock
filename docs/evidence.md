# Evidence boundaries

All quantitative throughput and scheduling claims come from synthetic paths. The published measurements below test whether a simplified device simulation reproduces a related observable. The paper and the software make no hardware-performance claim.

## Published measurements

The [Zenodo record, version 2](https://zenodo.org/records/13808824) identifies the figure dataset and the companion article by Hyyppä and colleagues, [PRX Quantum 5, 030353](https://doi.org/10.1103/PRXQuantum.5.030353). The archive itself could not be fetched in the build environment. The experimental inputs in [the comparison script](../scripts/experiment.py) are aggregate estimates printed in the [open paper, Figure 3(d,e)](https://arxiv.org/pdf/2402.17757v2#page=7) and [Section III](https://arxiv.org/html/2402.17757v2#S3). No curve was digitized. The displayed 6.25 ns example and the multi-run mean for FAST leakage are different estimates.

| Pulse | Time (ns) | Observable per native gate | Published (ppm) | Simulated (ppm) | Simulated minus published (ppm) |
| --- | ---: | --- | ---: | ---: | ---: |
| Cosine DRAG-L | 6.25 | RB error | 730 ± 50 | 576.3 | −153.7 |
| FAST DRAG-L | 6.25 | RB error | 180 ± 20 | 109.4 | −70.6 |
| Cosine DRAG-L | 6.25 | Leakage RB | 410 ± 90 | 709.9 | +299.9 |
| FAST DRAG-L | 6.25 | Leakage RB | 18 ± 5 | 18.0 | −0.01 |
| Cosine DRAG-L | 10.8 | RB error | 184 ± 6 | 165.5 | −18.5 |
| FAST DRAG-L | 7.9 | RB error | 156 ± 7 | 128.6 | −27.4 |

RB means randomized benchmarking. Published uncertainties are as reported. Differences use unrounded simulations. The model constructs a Clifford group, propagates the exact sequence average conditional on each ideal group product, applies its noisy inverse, and fits the ground and second-excited populations versus length. The experimental targets do not enter the pulse calibration. These observables differ from the computational-subspace survival and target-state overlaps used to qualify work. [Full fit inputs and outputs](../results/experiment.json) include the sequence-length grid.

The device, decomposition, calibration procedure and electronics can differ from the experiment. The simulated error is low relative to all four published estimates. The FAST leakage agreement in one example is insufficient to validate the transmon, the policy or the clock.

## Starting points and definitions

* [Marciniak et al.](https://arxiv.org/abs/2602.11912) motivate the decision-time comparison. The timings in the benchmark are assumptions and do not reproduce an FPGA controller.
* [Wright et al.](https://arxiv.org/abs/2511.22580) motivate ensembles over drive and detuning errors. The included long pulse was independently optimized in a different basis.
* [Motzoi et al.](https://arxiv.org/abs/0901.0534) describe derivative-based leakage suppression.
* [Nielsen](https://arxiv.org/abs/quant-ph/0205035) and [Wood and Gambetta](https://arxiv.org/abs/1704.03081) give background on averaged gate fidelity and leakage. The article derives the score using the Haar second moment and retains the lost trace.

## Numerical sensitivity

The [solver cross-check](../results/numerics.json) compares a split Lindblad channel against independent integration of the matrix equation. At a 0.125 ns step the largest sampled absolute infidelity difference is 4.19 ppm. The largest discrepancy in the robust leakage under mismatch from retaining four levels instead of three is about 85 ppm. The same change from five to six is about 0.003 ppm. The sign of a decision near either threshold is sensitive to the plant and numerical resolution.

[Rescoring](../results/rescore.json) keeps actions and timestamps fixed. [Four-level replay](../results/four_level.csv) recomputes observations and actions, with the controller still using three levels. Three of eight information-policy schedules changed on the mismatch subset, and the largest absolute throughput shift was 4.48 million/s. The small subset and simultaneous grid and time-step changes preclude a distributional convergence claim.

The [separate stress sweep](../results/leakage_stress.csv) probes sensitivity to anharmonicity without changing thresholds. At −200 MHz, +1.15 MHz residual detuning and unit gain, the robust pulse passes the error limit but breaches the leakage limit at all three tested level counts. The main and map runs contain zero leakage-only rejections.

A supported recovery check is evidence under the controller model. In [the held-out check audit](../results/recovery_check.csv), 14 of 120 supported work-policy changes on mismatch paths were followed by a failed first gate. Those observations share trajectories. The interval calculation resamples paths, then recomputes event-weighted ratios. The audit does not measure the causal effect of eliminating the check.
