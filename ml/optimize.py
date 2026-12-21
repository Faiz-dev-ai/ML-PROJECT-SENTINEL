"""H07: select on training folds, compare calibration and cutoffs on validation."""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from xgboost import XGBClassifier

from compare import evaluate
from dataset import INPUTS, SEED, TARGET, partitions
from features import pipeline

OUT = Path(__file__).parent / 'docs'


def searches():
    yield 'Forest', RandomForestClassifier(n_estimators=300, random_state=SEED, n_jobs=2), {
        'classifier__min_samples_leaf': [1, 3],
        'classifier__class_weight': [None, 'balanced']}
    yield 'XGBoost', XGBClassifier(n_estimators=200, learning_rate=.08,
                                   random_state=SEED, n_jobs=2), {
        'classifier__max_depth': [3, 4],
        'classifier__scale_pos_weight': [1, 5]}


def tune(x, y, folds):
    tables, winners = [], {}
    for name, model, params in searches():
        search = GridSearchCV(pipeline(model), params, scoring='average_precision',
                              cv=folds, error_score='raise', return_train_score=True)
        search.fit(x, y)
        winners[name] = search.best_estimator_
        results = pd.DataFrame(search.cv_results_)
        cols = ['params', 'mean_train_score', 'mean_test_score', 'std_test_score']
        cols += [f'split{i}_test_score' for i in range(folds.n_splits)]
        table = results[cols].copy()
        table.insert(0, 'family', name)
        tables.append(table.rename(columns=lambda c: c.replace('test_score', 'fold_AP')))
        print(name, search.best_score_, search.best_params_, flush=True)
    cv = pd.concat(tables, ignore_index=True).sort_values('mean_fold_AP', ascending=False)
    cv.to_csv(OUT/'h07_cv.csv', index=False)
    return winners[cv.iloc[0].family]


def reliability(y, scores):
    # Fixed bins make rare high-score estimates and their sample sizes visible.
    data = pd.DataFrame({'label': np.asarray(y), 'score': scores})
    bins = pd.cut(data.score, np.linspace(0, 1, 11), include_lowest=True)
    return data.groupby(bins, observed=True).agg(
        count=('label','size'), mean_score=('score','mean'), rate=('label','mean')
    ).rename_axis('bin').reset_index()


def thresholds(y, scores):
    rows = []
    for t in range(5, 100, 5):
        rows.append(dict(threshold=t/100, **evaluate(y, scores, t/100)))
    return pd.DataFrame(rows).sort_values(['F1','recall','threshold'],
                                          ascending=[False,False,False])


def run():
    train, valid, _ = partitions()
    x, y = train[INPUTS], train[TARGET]
    folds = StratifiedKFold(5, shuffle=True, random_state=SEED)
    model = tune(x, y, folds)
    scores, metrics, bins = {}, [], []
    for method in ['raw', 'sigmoid', 'isotonic']:
        candidate = model
        if method != 'raw':
            candidate = CalibratedClassifierCV(model, method=method, cv=folds, ensemble=False)
            candidate.fit(x, y)
        s = candidate.predict_proba(valid[INPUTS])[:, 1]
        scores[method] = s
        metrics.append(dict(method=method, **evaluate(valid[TARGET], s)))
        bins.append(reliability(valid[TARGET], s).assign(method=method))
    comparison = pd.DataFrame(metrics)
    comparison.to_csv(OUT/'h07_calibration.csv', index=False)
    best = comparison.loc[comparison.Brier.idxmin(), 'method']
    sweep = thresholds(valid[TARGET], scores[best]).assign(method=best)
    sweep.to_csv(OUT/'h07_thresholds.csv', index=False)
    points = pd.concat(bins)
    points.to_csv(OUT/'h07_reliability.csv', index=False)
    print(comparison.round(4).to_string(index=False), sweep.head(1).to_string(index=False))
    from matplotlib.figure import Figure
    fig = Figure(figsize=(7, 5), layout='constrained')
    ax = fig.subplots()
    ax.plot([0, 1], [0, 1], '--', color='gray', label='Ideal')
    for method, group in points.groupby('method'):
        ax.plot(group.mean_score, group.rate, 'o-', label=method)
    ax.set(xlabel='Mean score in bin', ylabel='Observed failure fraction',
           title='AI4I validation | 1,500 observations, 51 failures')
    ax.legend()
    fig.savefig(OUT/'h07_reliability.png', dpi=150)


if __name__ == '__main__':
    run()
