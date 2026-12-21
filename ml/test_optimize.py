import numpy as np
import pytest
from compare import evaluate
from optimize import reliability, thresholds


def test_threshold_includes_boundary_and_preserves_ranking():
    scores = np.array([.1, .3, .5, .9])
    labels = [0, 1, 0, 1]
    default = evaluate(labels, scores)
    lower = evaluate(labels, scores, .3)
    assert default['FP'] == 1
    assert default['FN'] == 1
    assert lower['FN'] == 0
    assert default['AP'] == lower['AP']
    assert default['Brier'] == lower['Brier']


def test_sweep_prefers_recall_on_equal_f1():
    sweep = thresholds([1, 0, 0, 1], np.array([.9, .7, .5, .3]))
    assert len(sweep) == 19
    assert sweep.iloc[0].threshold == .3
    assert sweep.iloc[0].recall == 1


def test_bins_include_endpoints():
    bins = reliability([0, 1, 1], np.array([0., .05, 1.]))
    assert bins['count'].tolist() == [2, 1]
    assert bins.rate.tolist() == [.5, 1.]
    assert bins.mean_score.iloc[0] == pytest.approx(.025)
