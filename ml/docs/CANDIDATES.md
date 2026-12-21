# Pre-H12 | Rebuild the two weighted candidates

Use the [H10 environment and AI4I setup](../H10.md) from ml/. Download the Kaggle training CSV using the curl command in [the external check](EXTERNAL_CHECK.md). Only the two source CSVs, pinned environment and committed reports are required. Run:

```powershell
.\.venv\Scripts\python candidates.py
```

This creates the ignored local artifacts/weighted-v1.joblib. It checks the [five-fold F1 grid](weighted_grid.csv), reloads both models and verifies scores and error counts against the [comparison](weighted_comparison.csv). No final test scoring is required. Only load your trusted local build.

| Key | Model | Score cutoff | AI4I FP / FN | Kaggle FP / FN |
|---|---|---:|---:|---:|
| Forest | Weighted Random Forest | 0.33 | 3 / 13 | 221 / 231 |
| XGBoost | Weighted XGBoost | 0.32 | 4 / 15 | 245 / 232 |

For offline use from ml/, load with joblib.load(candidates.PATH) and call candidates.predict(bundle, name, frame) with a six-column telemetry DataFrame. Each score at or above its own cutoff returns failure=True. These are uncalibrated scores. Preserve the original API bundle and controller settings until paired simulator trials. The earlier 0.15 experiment is historical.
