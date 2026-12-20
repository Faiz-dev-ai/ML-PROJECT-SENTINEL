"""Reproducible exploratory Gaussian/categorical naive Bayes baseline.

No deployment or intervention logic. IDs and all failure-mode labels are
excluded from inputs. Random holdout is exploratory, not temporal validation.
Usage: python scripts/train_ai4i_baseline.py /path/to/official.zip
"""
import csv
import io
import json
import math
import random
import statistics
import sys
import zipfile

FEATURES = ("Air temperature [K]", "Process temperature [K]",
            "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]")


def train_and_evaluate(path):
    with zipfile.ZipFile(path) as archive:
        rows = list(csv.DictReader(io.StringIO(archive.read("ai4i2020.csv").decode())))
    rng = random.Random(42)
    train, test = [], []
    for label in ("0", "1"):
        group = [row for row in rows if row["Machine failure"] == label]
        rng.shuffle(group)
        split = int(.8 * len(group))
        train.extend(group[:split])
        test.extend(group[split:])
    models = {}
    for label in ("0", "1"):
        group = [row for row in train if row["Machine failure"] == label]
        models[label] = {
            "prior": len(group) / len(train),
            "gaussians": [(statistics.mean(float(r[f]) for r in group),
                           max(statistics.pvariance(float(r[f]) for r in group), 1e-9))
                          for f in FEATURES],
            "types": {t: (sum(r["Type"] == t for r in group) + 1) / (len(group) + 3)
                      for t in ("L", "M", "H")},
        }
    def predict(row):
        scores = {}
        for label, model in models.items():
            score = math.log(model["prior"]) + math.log(model["types"][row["Type"]])
            for feature, (mean, variance) in zip(FEATURES, model["gaussians"]):
                score -= .5 * (math.log(2 * math.pi * variance) +
                               (float(row[feature]) - mean) ** 2 / variance)
            scores[label] = score
        return int(scores["1"] > scores["0"])
    tp = fp = tn = fn = 0
    for row in test:
        prediction, actual = predict(row), int(row["Machine failure"])
        tp += prediction == actual == 1
        tn += prediction == actual == 0
        fp += prediction == 1 and actual == 0
        fn += prediction == 0 and actual == 1
    return dict(seed=42, train_rows=len(train), test_rows=len(test),
                features=list(FEATURES) + ["Type"], tp=tp, fp=fp, tn=tn, fn=fn,
                precision=tp/(tp+fp) if tp+fp else 0,
                recall=tp/(tp+fn), f1=2*tp/(2*tp+fp+fn),
                accuracy=(tp+tn)/len(test),
                balanced_accuracy=.5*(tp/(tp+fn)+tn/(tn+fp)),
                limitations="Exploratory random split; no temporal/generalization claim; correlated features violate naive Bayes independence.",
                model=models)


if __name__ == "__main__":
    print(json.dumps(train_and_evaluate(sys.argv[1]), indent=2))
