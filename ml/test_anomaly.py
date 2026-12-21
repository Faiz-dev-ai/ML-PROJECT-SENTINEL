import numpy as np
import pytest
from anomaly import cutoff, detect, fit_detector, signals
from dataset import INPUTS, TARGET, partitions


def test_alert_budget():
    values = np.arange(1400)
    limits = [cutoff(values, b) for b in [.005, .01, .02]]
    assert limits[0] > limits[1] > limits[2]
    assert (values > limits[1]).sum() == 13
    with pytest.raises(ValueError):
        cutoff(values, 0)


def test_independent_scores():
    train, valid, _ = partitions()
    model, calibration = fit_detector(train[INPUTS])
    assert len(calibration) == 1400
    x = valid[INPUTS].head(50)
    scores = -model.score_samples(x)
    result = detect(model, x, scores[0])
    assert result.index.equals(x.index)
    assert not result.is_anomaly.iloc[0]
    np.testing.assert_array_equal(result.is_anomaly, scores > scores[0])
    np.testing.assert_allclose(result.anomaly_score, detect(
        model, x[INPUTS[::-1]], cutoff(calibration)).anomaly_score)
    with pytest.raises(ValueError):
        signals(x.assign(**{TARGET: 1}))
    with pytest.raises(ValueError):
        signals(x.assign(torque=np.inf))
