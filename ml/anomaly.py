"""H08 independent novelty screening. Larger scores mean more unusual readings."""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer

from dataset import INPUTS, SEED, TARGET, partitions
from features import derive

OUT = Path(__file__).parent / 'docs'
BUDGET = .01


def signals(frame):
    # Avoid double-counting RPM via omega and rare grades via one-hot indicators.
    return derive(frame)[INPUTS[1:] + ['temperature_difference', 'mechanical_power']]


def fit_detector(features):
    reference, calibration = train_test_split(features, test_size=.2, random_state=SEED)
    model = Pipeline([
        ('signals', FunctionTransformer(signals)),
        ('forest', IsolationForest(n_estimators=200, max_samples=256,
                                   random_state=SEED, contamination='auto'))
    ])
    model.fit(reference)
    return model, -model.score_samples(calibration)


def cutoff(calibration, budget=BUDGET):
    if not 0 < budget < 1:
        raise ValueError('Alert fraction must be between zero and one')
    return float(np.quantile(calibration, 1-budget, method='higher'))


def detect(model, features, threshold):
    scores = -model.score_samples(features)
    return pd.DataFrame({'anomaly_score': scores, 'is_anomaly': scores > threshold},
                        index=features.index)


def run():
    train, valid, _ = partitions()
    model, calibration = fit_detector(train[INPUTS])
    rows = []
    for budget in [.005, BUDGET, .02]:
        limit = cutoff(calibration, budget)
        flags = detect(model, valid[INPUTS], limit).is_anomaly
        for grade in ['all', 'L', 'M', 'H']:
            subset = valid if grade == 'all' else valid[valid.product_type == grade]
            alerts = flags.loc[subset.index]
            positive = subset[TARGET].eq(1)
            rows.append(dict(budget=budget, threshold=limit, grade=grade,
                             observations=len(subset), alerts=alerts.sum(),
                             rate=alerts.mean(), failures=positive.sum(),
                             flagged_failures=(alerts & positive).sum(),
                             flagged_negatives=(alerts & ~positive).sum()))
    report = pd.DataFrame(rows)
    report.to_csv(OUT/'h08_alerts.csv', index=False)
    print(report.round(5).to_string(index=False))

    # Controlled sensitivity check, never included in observed validation counts.
    probe = valid[INPUTS].copy()
    probe['torque'] = probe.torque.sample(frac=1, random_state=SEED).to_numpy()
    limit = cutoff(calibration)
    print('Shuffled torque alerts:', detect(model, probe, limit).is_anomaly.sum())
    # Compare a single feature against the same training-derived reference band.
    low, high = signals(train[INPUTS]).mechanical_power.quantile([.005, .995])
    for name, frame in [('original', valid[INPUTS]), ('shuffled', probe)]:
        power = signals(frame).mechanical_power
        print(name, 'outside central 99% training power band:', (~power.between(low, high)).sum())
    print('Power band (W):', low, high)


if __name__ == '__main__':
    run()
