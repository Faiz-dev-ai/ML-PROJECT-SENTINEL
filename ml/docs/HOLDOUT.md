# Pre-H12 final AI4I holdout | 2026-12-21

The original 1,500-row test partition is now used. The source archive digest and CSV contents matched. Seed 42 reproduced disjoint row IDs and no six-input matches with AI4I training or validation. The weighted experiment had also excluded exact AI4I matches from Kaggle. Kaggle is a synthetic derivative, so this comparison does not establish independent real-world transfer.

Run recorded by final_holdout.py using both saved artifacts and previously fixed cutoffs. No retraining. Stratification uses the target to reconstruct the original partition. Only sensor inputs and their derived values reach the models. Predictions were saved in ignored data/raw/holdout_scores.csv before label comparison. [Metrics and model fingerprints](holdout_metrics.csv).

| Model | Cutoff | Detected | Missed | False alarms | Correct negatives | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Calibrated forest | 0.25 | 46 | 5 | 9 | 1440 | 0.8679 |
| Weighted XGBoost | 0.15 | 47 | 4 | 7 | 1442 | 0.8952 |

Both missed the same four failures. XGBoost caught one extra failure, removed five forest false alarms and added three new ones. A paired row bootstrap (20,000 draws, seed 42) gives a 95% percentile interval of −2.26 to +8.08 percentage points for the F1 difference. This assumes independent rows. Only 51 positives were available.

Prefer weighted XGBoost for H12 shadow evaluation against the forest. Verify calibration, SHAP, latency and H11 score thresholds before promotion. Never treat repeated runs on this split as new evidence.
