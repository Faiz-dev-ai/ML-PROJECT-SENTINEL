import numpy as np
from compare import evaluate
from transfer import curve, weights, GRID


def test_source_balance():
    w = weights(7, 61)
    np.testing.assert_allclose([w[:7].sum(), w[7:].sum()], [34,34])


def test_grid_agrees_with_classifier_metrics():
    y = np.array([0,0,1,1,1])
    scores = np.array([.01,.25,.25,.61,.99])
    df = curve(y, scores)
    for t in GRID[::8]:
        metrics = evaluate(y,scores,t)
        for field in ('FP','FN','F1'):
            np.testing.assert_allclose(df.loc[t,field], metrics[field])
