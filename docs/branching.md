# Branch file format

A trajectory file contains `demand`, `seed`, `knots` and a boolean `mismatch`. The common device clock starts at zero. Each knot is a row of time in ns, absolute detuning in MHz, fractional drive error, and assignment bias. Adjacent knots are linearly interpolated. They must span the whole horizon in strictly increasing order.

In an edit file the outer key is the policy, and each inner key is a zero-based batch number. The graphical editor labels batches from one. For example, the following JSON changes the seventh batch of the information policy and the eighth batch of the work policy.

```json
{
  "information": {"6": {"probe": "train", "apply": "hold"}},
  "value": {"7": {"probe": "ramsey+", "apply": "correct"}}
}
```

| Field | Choices |
| --- | --- |
| `probe` | `auto`, `continue`, `reference`, `short`, `train`, `ramsey+` or `ramsey-` |
| `apply` | `auto`, `hold`, `correct`, or an absolute pair of trim indices such as `[1,-1]` |

Omitted fields preserve the policy choice. **Correct** forces the feasible nonzero change with the highest expected useful work. It can lose to holding. Manual tuning specifies the absolute frequency and gain indices. The first is in −6 to 6, in steps of 0.35 MHz. The second is in −5 to 5, where index a commands an amplitude multiplier of 1/(1 + 0.02a). The current index on each axis may move by at most two. A change requires a diagnostic in that batch and enough time for a fresh recovery check. A request outside these constraints is rejected.

The included [hold](../examples/hold.json) and [correct](../examples/correct.json) files leave the probe unchanged. With [the example path](../examples/gradual.json), both therefore consume the same seventh-batch Ramsey observations before the intervention. The controller is free to adapt to new evidence in subsequent batches.

The **Export replay** button writes one common trajectory and two ledgers. The CLI accepts ordinary runs, pairs with duplicate policies from the editor and portable browser replays. Portable exports use the supplied common input and regenerate the Python model's input identifiers. The verifier checks the event log, estimated probabilities and forecasts, work counts, charges, per-batch metrics and totals. It does not treat an exported file as a signed attestation.
