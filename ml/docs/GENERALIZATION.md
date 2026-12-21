# Pre-H12 transfer review | 2026-12-21

## Weighted forest and XGBoost cutoff comparison

After transfer.py, final_holdout.py (existing fingerprint only) and unseen_check.py have produced their files, run python tune_forest.py from ml. Do not repeat the holdout. Both models use identical engineered inputs and equal source weights. Five stratified folds per source (seed 711) produce out-of-fold scores on 7,000 AI4I and 67,482 Kaggle fit rows. Maximize the equally weighted mean of both F1 scores over 0.01–0.99 in 0.01 steps, choosing the lowest tied cutoff.

[Training grid](weighted_grid.csv) selected forest 0.33 (0.6862 mean F1) and XGBoost 0.32 (0.6816). [Comparison](weighted_comparison.csv) includes the original 0.15 reference and previously saved stress scores. No fresh test claims. The forest at 0.33 beats tuned XGBoost on both labelled comparisons but detects only 34.66% of synthetic rule violations versus 60.77% for XGBoost. Track both in H12. The forest here differs from the deployed AI4I-only calibrated classifier. These score thresholds are model-specific and do not set controller policy.

## Additional unseen checks

Download [Kaggle test.csv](https://github.com/MT121201/Binary-Classification_of_Machine_Failures/blob/main/test.csv) as data/raw/s3e17_test.csv. After the five-method study and frozen comparison, run python unseen_check.py from ml. [Results](unseen_checks.csv) compare the fingerprint-verified weighted XGBoost with a new 300-tree forest using the same training partitions, engineered inputs and equal total source weights. Both use 0.15 for illustration. The forest has no independently selected cutoff.

Exclude repeated input tuples and matches to either original file. The 89,241 Kaggle rows lack the actual target. A positive means any mode flag, which disagreed with 822 of 136,429 labelled Kaggle rows. The separate 20,000 generated rows use only heat, power and strain rule labels. Neither test verifies independent industrial performance. XGBoost led on precision, average precision and F1. The forest had higher recall. Keep both out of automatic promotion.

From ml/ reproduce [the frozen benchmark](EXTERNAL_CHECK.md) first, then run `.\.venv\Scripts\python investigate.py` and `.\.venv\Scripts\python -m pytest -q`. Keep the original H10 bundle and predictions paired. Neither the reserved AI4I test outcomes nor simulator data enter this study.

## Error investigation

[Groups](error_groups.csv) use the published AI4I rules on recorded readings. Power, heat and strain groups overlap. Their union contained 37/37 positives on AI4I validation but only 1,007/2,743 positives externally. This change in the relationship between signals and labels helps explain 1,697 of 2,097 false alarms inside these boundaries. Power alone accounted for 1,045. Failure prevalence also fell from 3.40% to 1.46%, reducing the fraction of alerts that are true failures.

Of 834 missed failures, 828 crossed none of those three boundaries, including 650 with wear below 200 minutes. Among all misses, 299 had no active failure flag. The remaining flags included 210 overstrain and 143 heat flags. The data cannot establish the physical cause. No flags, labels or IDs enter predictors.

## Experiment and limitations

Seed 711 stratified Kaggle rows into 67,482 fit, 33,741 cutoff selection and 33,742 comparison rows. The previous full benchmark was already inspected. Keep the original benchmark result for the frozen model only. This is exploratory adaptation to related synthetic data. The comparison rows were excluded from fitting and cutoff calculation, but the balanced objective was introduced after inspecting the first results. This is not independent final validation.

Compare the frozen forest with two XGBoost fits, one trained on AI4I training rows and one on Kaggle fit rows. Add grade-normalized wear × torque, heat margin and distance to the nearest power boundary. Recompute from six fields and omit redundant angular speed. The comparison does not isolate each feature's contribution.

[Results](candidate_metrics.csv) list the original cutoff first, then maximum tuning F1 for each predictor and the adapted balanced choice last. Maximizing F1 alone gave 175 false alarms but 271 misses. Instead minimize the larger of FP and FN counts relative to their respective original counts on tuning rows. This gives about 0.1236 on the adapted score scale.

| Comparison split | False alarms | Misses | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Original forest | 532 | 206 | 35.04% | 58.22% | 0.4375 |
| Adapted balanced | 461 | 191 | 39.58% | 61.26% | 0.4809 |

Paired class-wise bootstrap intervals for errors avoided were 29–111 false alarms and 3–28 misses (95%, 10,000 draws). These assume independent rows and fixed choices. They exclude model selection uncertainty.

AI4I validation changed from 8 false alarms and 12 misses to 20 and 10. Keep ai4i-1.0.0 active. The ignored experimental_s3e17.json requires investigate.engineered and the exact final adapted threshold in the metrics file. Its scores are not separately calibrated. Before promotion compare candidates on fresh representative simulator cases, validate calibration and revisit H11 thresholds.
