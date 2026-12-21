# Frozen classifier check | Kaggle Playground S3E17

From ml/ with the H10 bundle and original AI4I CSV present, run in PowerShell:

```powershell
curl.exe -fsSL https://raw.githubusercontent.com/MT121201/Binary-Classification_of_Machine_Failures/main/train.csv -o data/raw/s3e17.csv
.\.venv\Scripts\python evaluate_external.py
```

The [competition mirror](https://github.com/MT121201/Binary-Classification_of_Machine_Failures) describes a synthetic derivative. Its labelled train.csv is evaluation-only here. Exclude 425 rows matching any original AI4I six-feature tuple and 1,039 additional repeated tuples (keep first by file order). Save predictions under ignored data/raw before loading labels. No fitting or threshold changes. The original reserved test labels remain unused.

At 0.25 the model found 1,138 of 1,972 failures, missed 834 and raised 2,097 false alarms. See [metrics](external_metrics.csv). Recall 57.71% and precision 35.18% warrant monitoring only. Even score 1.0 does not guarantee failure. Ranking outperformed a constant score by average precision, but Brier loss was worse. This measures transfer to related synthetic data, not operational reliability or advance warning. Keep this result as a benchmark and use separate data for any tuning.
