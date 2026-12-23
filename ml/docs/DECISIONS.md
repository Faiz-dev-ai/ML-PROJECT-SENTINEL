# ML decisions

## 2026-12-23 | H12 F10 replay

Pin 73ae547 for monitoring. Preserve the archived F07 baseline. Verify prediction and command history separately from execution. Keep shared control disabled pending Faiz's atomic generation guard and joint contract review. [Results](../H12.md)

## 2026-12-22 | F07-B coordination

Retain both frozen classifiers and H11 numeric settings. Separate proposal from confirmed execution. Require authoritative load, correlated receipts and new persistence before escalation. Current legacy transport remains monitoring or warning only. [Evidence and contract draft](F07B_HANDOFF.md).

## H12 | First simulator comparison

Keep the deployed service unchanged. Weighted XGBoost led on alert coverage near overstrain failures and loopback latency. Neither candidate improved production or prevented failures. Review H11's power-based trigger against Faiz's overstrain rule before additional trials. See [paired runs](../H12.md).

## Pre-H12 candidate freeze

Retain both [weighted models](CANDIDATES.md) with the training-fold mean F1 cutoffs. Keep trained files local and reproduce them with candidates.py. No runtime promotion.

## 2026-12-21 | Weighted forest follow-up

Compare [both weighted candidates](GENERALIZATION.md) during H12. Keep the current API unchanged. The best F1 threshold can reduce recall considerably. Evaluate misses, false interventions and actual downtime before promotion.

## 2026-12-21 | Frozen AI4I comparison

Prefer weighted XGBoost for the next simulator evaluation. Keep the calibrated forest in the API until fresh paired simulations and score-dependent controller checks. The [holdout](HOLDOUT.md) is spent. Do not tune on these results.

## 2026-12-21 | Five training methods

Retain the deployed forest. [Equal-source weighting](FIVE_METHODS.md) at 0.15 is a candidate for fresh evaluation only. Comparison labels influenced that cutoff.

## 2026-12-21 | Pre-H12 model review

Keep the deployed forest. A separate Kaggle-adapted XGBoost candidate reduced both external error counts but raised AI4I false alarms. See [evidence and reproduction](GENERALIZATION.md). Do not use the adapted model for a fresh claim on the full Kaggle dataset.

## 2026-12-21 | H11 simulation controller

Keep proposals opt-in with one in-memory worker. F07 accepts null, WARN, REDUCE_LOAD and CONTROLLED_SHUTDOWN. Use only this subset. Independent anomaly evidence can prompt review. Require sustained high model scores and high power for state-changing proposals. The thresholds are unvalidated demonstrations. Backend execution, authorization and rejection stay with Faiz. His current request cannot confirm applied load or whether a prior proposal succeeded. Check immediate power failure timing and acknowledgements before autonomous experiments. See [policy and configuration](../H11.md).

## 2026-12-21 | H10 monitoring API

Load a versioned Joblib bundle once at startup. Refit H07 and H08 on their existing training partitions and store H09 reference rows locally. Check both pipelines after serialization. Keep ML dependencies separate from Faiz's backend. Use F07 schema 1.0.0, echo correlation and return no intervention. No agreed risk bands exist, so use the permitted unknown value. No simulator or shared schema changes. See [runbook](../H10.md).

## H09 | Open feature discussion with Faiz | 2026-12-21

**No additional inputs required now.** Preserve the six-field contract. No changes approved or requested from the simulator.

| Candidate | Decision for discussion |
|---|---|
| Mechanical power (W), angular speed (rad/s), process minus air temperature (K) | Already derived internally. If displayed, compute from matching readings. Avoid duplicate inputs with conflicting values. |
| Active cutting minutes, completed process cycles, requested load and commanded RPM | Existing operational context could help distinguish changing conditions. Keep outside the classifier until we have matched historical features and labels, timing and reset definitions, and evidence of improvement. Commands after a decision would leak its outcome. |
| Recent torque variability or temperature slope | Optional history-based features. Need per-machine ordered windows, gap handling and time-based evaluation. AI4I row order alone is insufficient. |
| Signed contributions, baseline and derived-feature details | Optional explanation outputs only. Agree on a separate detail view or versioned response before sending them. |

Before changing inputs, agree with Faiz on observability before inference, units, cadence, missing data, schema version and backward compatibility. Compare against the six-input baseline on independent scenarios. Exclude hidden simulator faults and failure indicators.

## H09 | Explanation scope

Run `.\.venv\Scripts\python explain.py` from ml. Refit H07's 300-tree isotonic forest on training data. Exact enumeration in NumPy avoids a new dependency and explains the calibrated pipeline, including recomputed engineered features. TreeExplainer on the underlying forest alone would explain a different score. Exactness applies to the chosen 32-row background. Mixing correlated inputs can produce unlikely combinations. Investigate background sensitivity before operational use.

The [F07 schema at 3d97b70](https://github.com/Faiz-dev-ai/ML-PROJECT-SENTINEL/blob/3d97b7032d0cd2244357f07cb20216e1e1b2753f/backend/intelligence/schemas.py) permits up to six distinct original names. Rank nonzero effects by absolute size, including protective effects. Keep signs and numbers local. Only f07_fragment belongs inside Prediction. This is not a complete response. Benchmark 2,048 hybrid evaluations per observation against the backend timeout in H10.

## 2026-12-21 | H08 independent anomaly monitoring

From ml run `.\.venv\Scripts\python anomaly.py` and `.\.venv\Scripts\python -m pytest -q`. Use seed 42, 200 trees and 256 observations per tree. Fit on 5,600 unlabeled training observations, including possible faults. Use the remaining 1,400 to estimate a high score quantile. No failure labels enter fitting or cutoff selection. The final test set remains reserved.

Validate all six inputs but score only five numeric signals plus temperature gap and mechanical power. Avoid counting RPM twice via angular speed or isolating rare product grades because of category frequency. This can miss grade-specific anomalies. Inspect [grade breakdowns](h08_alerts.csv) cautiously given only 117 H validation rows.

Provisional 1% reference budget, independent of H07. With strict greater-than and the higher empirical quantile this allows up to 13 of 1,400 calibration points. Actual validation volume can differ. At 0.5%, 1% and 2% settings, respectively, 12, 17 and 32 of 1,500 rows triggered. Failure overlap was 6, 7 and 10. No verified anomaly labels exist. Do not interpret these as anomaly accuracy.

Seeded torque permutation preserved individual ranges but broke pairings. Forest alerts fell from 17 to 10. A diagnostic outside the central 99% training power interval (3560.82–9115.67 W) rose from 12 to 179. The forest alone is unreliable for this shift. Keep the power comparison as a sensitivity experiment, separate from alert outputs and safety limits. Validate against simulator scenarios before operational use.

## H07 | Provisional operating point

Run `.\.venv\Scripts\python optimize.py` from ml after H02 setup and requirements installation. Run `.\.venv\Scripts\python -m pytest -q` to verify. No model artifact is saved.

1. [Five-fold results](h07_cv.csv). Search the full small grid on 7,000 training rows with shuffled stratified folds, seed 42. Each fold refits preprocessing. Compare leaf size and class weighting for 300-tree forests, depth and positive weighting for 200-round XGBoost. The original unweighted settings led each family. Forest mean AP 0.8764 (fold SD 0.0398) vs XGBoost 0.8701. The lead is small. Forest training AP 1.0 suggests overfitting. Leaf size 3 nearly tied at 0.8762.
2. [Calibration](h07_calibration.csv). Fit sigmoid and isotonic mappings to out-of-fold training scores for the selected configuration. Refit the underlying classifier on all training rows. On 1,500 validation rows isotonic gave lowest Brier loss (0.01082 vs raw 0.0111 and sigmoid 0.0113). Prefer isotonic provisionally for score quality despite AP declining from 0.8302 to 0.8156. Check [bin counts](h07_reliability.csv) alongside the diagram. Sparse bins are uncertain.
3. [Thresholds](h07_thresholds.csv). Maximize F1 over 0.05 to 0.95 in 0.05 steps, preferring recall then higher threshold on ties. No operating costs agreed. At 0.25 the calibrated classifier finds 39 of 51 failures with 8 false alarms. At 0.50 it finds 35 with 3 false alarms. This cutoff classifies a reading only. Controller rules remain separate.

![Validation reliability by score bin](h07_reliability.png)

Validation influenced calibration and cutoff selection and was used in H06. Metrics may be optimistic. Freeze choices before one final held-out evaluation. Simulator transfer and operational thresholds remain unverified.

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
