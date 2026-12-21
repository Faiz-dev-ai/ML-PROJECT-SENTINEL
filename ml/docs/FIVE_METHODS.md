# Pre-H12 | Five training strategies

Run `.\.venv\Scripts\python transfer.py` from ml with the [benchmark files](EXTERNAL_CHECK.md) and H10 bundle. Run `.\.venv\Scripts\python -m pytest -q` for tests.

Use 7,000 AI4I and 67,482 deduplicated Kaggle fit rows. Leave the previous Kaggle tuning partition unused. Compare on 1,500 AI4I validation and 33,742 Kaggle audit rows. Both comparison sets have been seen in prior experiments. The final AI4I test remains reserved.

XGBoost settings and engineered inputs match [the previous experiment](GENERALIZATION.md). Combined pools rows equally. Weighted gives each source half the total weight. Ensemble averages the two separate classifiers' scores. The deployed calibrated forest is a fixed baseline. Candidates use uncalibrated scores.

Five stratified folds per source generate out-of-fold scores. Select one common cutoff per method on a 0.01–0.99 grid maximizing the mean of the two F1 scores. The second policy adds training-fold recall floors of 77% and 59%, motivated by previous results. See [all metrics](five_methods.csv).

| Strategy | F1 cutoff | AI4I F1 | Kaggle F1 |
|---|---:|---:|---:|
| Deployed | .25 | .7959 | .4375 |
| AI4I only | .61 | .7674 | .4337 |
| Kaggle only | .24 | .7742 | .5010 |
| Combined | .23 | .7917 | .5128 |
| Weighted | .32 | .7912 | .5225 |
| Ensemble | .53 | .7407 | .5048 |

All five F1 cutoffs missed more failures on both sets. Recall floors reduced misses but raised AI4I false alarms. Neither policy beat the deployed F1 on both.

## Exploratory follow-up

Scanning comparison labels revealed [two weighted cutoffs](exploratory_cutoffs.csv) with no increase in either error count on either dataset. At .15 AI4I moved from 8 false alarms and 12 misses to 8 and 11. Kaggle moved from 532 and 206 to 361 and 202. At .16 Kaggle had 349 and 206. These findings are selection-biased. AI4I Brier loss worsened from .0108 to .0124. Keep the API unchanged. The local experimental_weighted.json requires investigate.engineered. Validate .15 on new labelled scenarios before considering recalibration, explanation and controller changes.
