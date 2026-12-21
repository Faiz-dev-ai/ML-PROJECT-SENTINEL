"""Exact interventional SHAP over six raw inputs, using an empirical background."""
import json
from math import comb
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.model_selection import StratifiedKFold

from dataset import INPUTS, SEED, TARGET, partitions
from features import derive, pipeline
from optimize import searches

OUT = Path(__file__).parent / 'docs'
N = len(INPUTS)
MASKS = (np.arange(2**N)[:, None] & (1 << np.arange(N))) != 0


def shap_values(score, x, background):
    """score accepts raw DataFrames and returns one failure score per row."""
    for frame in (x, background):
        if frame.empty:
            raise ValueError('Empty sample')
        derive(frame)
    ref = background[INPUTS].to_numpy()
    rows = x[INPUTS].to_numpy()
    # Retain observed fields in each subset, fill others from one reference row.
    batches = []
    for start in range(0, len(rows), 16):
        hybrids = np.where(MASKS[None, :, None, :],
                           rows[start:start+16, None, None, :], ref)
        frame = pd.DataFrame(hybrids.reshape(-1, N), columns=INPUTS)
        frame = frame.astype(dict.fromkeys(INPUTS[1:], float))
        scores = np.asarray(score(frame)).reshape(-1, len(MASKS), len(ref))
        batches.append(scores.mean(axis=2))
    values = np.vstack(batches)
    phi = np.zeros((len(rows), N))
    for j in range(N):
        for subset in np.flatnonzero(~MASKS[:, j]):
            weight = 1 / (N * comb(N-1, int(MASKS[subset].sum())))
            phi[:, j] += weight * (values[:, subset | (1 << j)] - values[:, subset])
    if not np.isfinite(phi).all():
        raise ValueError('Invalid contribution')
    np.testing.assert_allclose(values[:, 0] + phi.sum(axis=1), score(x), atol=1e-10, rtol=0)
    return values[0, 0], pd.DataFrame(phi, index=x.index, columns=INPUTS)


def wire_fields(row):
    """Only this fragment belongs in F07 Prediction. Rank by absolute effect."""
    effects = row[INPUTS].abs().sort_values(ascending=False, kind='stable')
    return {'contributing_features': effects[effects > 1e-12].index.tolist()}


def fit_classifier(train):
    _, forest, _ = next(item for item in searches() if item[0] == 'Forest')
    model = CalibratedClassifierCV(pipeline(forest), method='isotonic', ensemble=False,
                                   cv=StratifiedKFold(5, shuffle=True, random_state=SEED))
    model.fit(train[INPUTS], train[TARGET])
    return model


def run():
    train, valid, _ = partitions()
    model = fit_classifier(train)

    def score(frame):
        return model.predict_proba(frame)[:, 1]

    x = valid[INPUTS].sample(128, random_state=SEED)
    ref = train[INPUTS].sample(32, random_state=SEED)
    base, phi = shap_values(score, x, ref)
    scores = score(x)
    i = int(scores.argmax())
    row = phi.iloc[i]
    mean = phi.abs().mean().sort_values(ascending=False)
    mean.rename('mean_absolute_shap').to_csv(OUT/'h09_global.csv')
    report = dict(validation_index=int(x.index[i]), features=x.iloc[i].to_dict(),
                  baseline=float(base), model_score=float(scores[i]),
                  contributions=row.to_dict(), f07_fragment=wire_fields(row))
    (OUT/'h09_local.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(mean, report, 'max error', np.max(abs(base+phi.sum(axis=1)-scores)), flush=True)
    plots(mean, phi, base, row)


def plots(mean, phi, base, row):
    from matplotlib.figure import Figure
    fig = Figure(figsize=(12, 5), layout='constrained')
    left, right = fig.subplots(1, 2, sharey=True)
    names = mean.index[::-1]
    labels = [s.replace('_',' ').capitalize() for s in names]
    left.barh(labels, mean[names], color='#12756f')
    left.set(title='Average influence', xlabel='Mean absolute SHAP value')
    rng = np.random.default_rng(SEED)
    right.axvline(0, color='gray', lw=1)
    for j, name in enumerate(names):
        right.scatter(phi[name], j+rng.uniform(-.23,.23,len(phi)), s=12, alpha=.55,
                      c=np.where(phi[name]>=0,'#be542e','#2464a2'))
    right.set(title='Individual effects', xlabel='Change in calibrated failure score')
    fig.suptitle('SENTINEL  |  128 validation observations', fontsize=15)
    fig.savefig(OUT/'h09_summary.png', dpi=150)
    fig = Figure(figsize=(9, 5), layout='constrained')
    ax = fig.subplots()
    current = base
    for j, name in enumerate(row.abs().sort_values(ascending=False).index):
        delta = row[name]
        ax.barh(j, delta, left=current, color='#be542e' if delta>=0 else '#2464a2')
        ax.text(max(current,current+delta)+.012,j,f'{delta:+.4f}',va='center')
        current += delta
    ax.set_yticks(range(N), [s.replace('_',' ').capitalize() for s in row.abs().sort_values(ascending=False).index])
    ax.invert_yaxis()
    ax.margins(x=.18)
    ax.set(title=f'Highest score in sample  |  Baseline {base:.4f} → score {current:.4f}',
           xlabel='Cumulative model score contribution')
    fig.savefig(OUT/'h09_waterfall.png', dpi=150)


if __name__ == '__main__':
    run()
