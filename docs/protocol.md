# Evaluation protocol

The objective is the number of requested single-gate channels satisfying both
fixed upper bounds divided by the complete simulated time. Sequences of
diagnostic rotations have no value as requested work. No-run batches can
contribute zero useful work. A trajectory with no service has undefined
service-conditional mean infidelity and leakage.

## Study design

The development examples use seeds below 10000. The primary comparison uses
64 held-out path seeds from 40001 through 40064 in each regime. Drift-scale and
wait-cost sweeps use separate seeds beginning at 50001. Each seed generates a
fixed order book and a continuous piecewise-linear path before scheduling.
The seed also addresses matched shot uniforms by batch, role, probe, repeat
index and shot. Differences are paired within seed and regime. Neither batches
nor individual requests are independent replicates.

- Quiet uses a small random walk, sinusoid and static offset.
- Gradual adds a signed ramp and modulation in both detuning and gain.
- Abrupt inserts and removes an offset over finite ramps of 0.4% of the horizon.
- Readout uses quiet control drift with a temporary assignment shift.
- Mismatch uses the gradual path but changes anharmonicity, coherence,
  preparation and the line response only in the plant.

The scheduled horizon is 16 batches of 144 μs. Each requests 4200 to 8100
rotations. Pulses and shot sequences use the parameters at their midpoints.
This freezes the latent state during each nanosecond-scale operation. A block
of shots can span a drift transition. The filter still uses a static binomial
likelihood within each block. The result is a deliberately imperfect model.

## Decisions and accounting

The filter begins at a narrow calibration prior. Its joint grid has 17 frequency
values, 15 gain offsets and 3 assignment hypotheses. At fixed boundaries it
diffuses mass to neighboring bins and mixes in 7% of a broad jump distribution.
It never consumes work scores. A fresh measurement is required to change a
control. Every change spends programming and settling time then takes a new
train and Ramsey sample. A check updates the posterior and labels support
when the modeled passing probability reaches 0.90. An uncertain result remains
visible, carries into the next batch and does not veto the current service.

The two active design criteria are expected information about the frequency
and gain pair per second through the diagnostic decision, and expected passing
requests over the current and next two batches. The latter uses a static
latent-state approximation and assumes continuous service after the current
action through that lookahead. It sums over all possible bright counts and
takes the best feasible action conditional on each count. The realized policy
replans next batch. Information is credited only for observations available
before choosing the change. The recovery cost reduces the work score. All
physical and blocking charges apply on the realized clock under either rule.

The first-order comparison uses paired mean differences and two-sided 95%
percentile bootstrap intervals over complete paths. Intervals are pointwise.
Primary differences are value minus information and value minus nominal.
Additional comparisons are descriptive. Missed requests are unserved at
deadline. Rejections were served but failed one or both limits. Calibration
includes shot blocks, program time and settling. Downtime adds all blocking
decisions. Unused capacity is separately reported as idle. Mean infidelity
and leakage average over served gates within a path, then over paths.

A separate forced-action comparison uses the information controller at
zero-based batch six. It compares the best nonzero reachable correction with
holding after the same diagnostic, even if holding has higher predicted value.
Subsequent decisions follow the original policy in each arm. This contrast
includes the time and evidence of the mandatory recovery check. It is a
comparison of two simulated interventions, conditional on this protocol.

The break-even analysis varies the scale of the gradual path and additional
wait per diagnostic and check shot. It reports paired differences at sampled
points. Zero crossing between cells is not assumed. All conclusions concern
simulation only.

## Supplemental analyses

The [load comparison](../results/load_paired.csv) uses 32 additional gradual-drift paths with seeds 60001 through 60032. At each seed the demand count in every batch is divided by one, two or three and rounded down. All other exogenous inputs are unchanged. These comparisons and the checks below were added after the main study.

The [posterior audit](../results/recovery_check.csv) evaluates detuning and fractional gain root mean squared error just before and after a selected diagnostic, against the state at the end of its block. It also assesses forecasts of the first post-change gate. For changes with a supported check, false support is the fraction whose first served gate failed either true limit. The mean squared probability change subtracts the pre-check score from the post-check score for the same outcome. It is a forecast comparison on realized changes. It does not estimate what would have happened without the check. Intervals resample whole paths, then recompute event-weighted rates. The selected example is separate from these estimates.

For the higher-level sensitivity analysis, the first eight held-out gradual and first eight mismatch paths use four oscillator levels and a 0.0625 ns mesh. The controller remains the nominal three-level estimator. Frozen rescoring keeps the observed schedule unchanged. Closed-loop replay allows both outcomes and actions to change. Six additional anharmonicities from −250 through −200 MHz test whether leakage alone can change acceptance at the same limits.

See [branch syntax](branching.md) for explicit interventions and [evidence boundaries](evidence.md) for the fitted experimental observables.
