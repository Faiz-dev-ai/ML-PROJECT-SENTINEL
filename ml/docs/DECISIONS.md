# ML decisions

## 2026-12-21 | H03–H06

Use stratified seed 42 partitions and training-only EDA. Preserve rare extremes. Fit preprocessing inside each pipeline, scale logistic inputs only and derive power, angular velocity and temperature gap from observable signals. Compare unweighted candidates at 0.5 using average precision as the primary ranking metric. Random Forest leads provisionally. Keep XGBoost for its higher recall. See [validation trade-offs](../H03-H06.md). Reserve the test set for a frozen selection.

## H02 review outcome

Recommend AI4I for current-condition classification after Faiz's six-field sample passed local checks. Preserve fractional RPM and wear. CSV integer parsing is specific to the archive. Shared synthetic rules can inflate apparent transfer, so evaluate physical scenarios separately. See [review](DATASET.md).

## 2026-12-21 | H02 provisional selection

Prefer AI4I for six observable inputs and a current binary label pending simulator review. See [comparison and audit](DATASET.md). Preserve Machine failure as published despite 27 disagreements with mode flags. Reconstructing labels would change the task. Investigate these cases in H03. Use decimal arithmetic for temperature thresholds to avoid binary rounding at 8.6 K. The local archive digest detects changes on rerun, not independent publisher authentication.

## 2026-12-21 | H01 problem definition

- Keep all deliverables under ml/ on feature/haridhar-ml, including documentation and any later controller. The checkout has no source/ parent inside the repository.
- Start with binary classification of the current observation. A single output is easy to evaluate against a binary label but cannot tell us the failure mechanism or time to failure. AI4I is a candidate pending H02 verification. Exclude identifiers and failure indicators to avoid shortcuts and leakage.
- Keep unusual readings separate from failure evidence. A novel operating regime can be healthy. Separate outputs require independent evaluation.
- The model assesses conditions, the controller considers history and selects an action, and Faiz's simulator executes it subject to its safeguards. This separation lets us test each component independently. It requires agreement on telemetry and commands.
