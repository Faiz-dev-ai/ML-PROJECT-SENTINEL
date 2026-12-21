import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression
from dataset import partitions, INPUTS, TARGET
from features import pipeline, derive
from compare import evaluate


def test_split():
    train, valid, test = partitions()
    assert list(map(len, (train, valid, test))) == [7000,1500,1500]
    assert len(set(train.index) | set(valid.index) | set(test.index)) == 10000
    assert partitions()[0].index.equals(train.index)


def test_physics():
    x = partitions()[0][INPUTS].iloc[:1].astype({'rotational_speed':float,'tool_wear':float})
    x['rotational_speed'] = 60.5
    x['tool_wear'] = 1.5
    row = derive(x).iloc[0]
    assert row.mechanical_power == pytest.approx(row.torque * np.pi * 60.5/30)
    assert row.temperature_difference == pytest.approx(row.process_temperature-row.air_temperature)
    assert row.tool_wear == 1.5
    assert 'omega' not in x


@pytest.mark.parametrize('field,value', [('HDF',1), (TARGET,0), ('UDI',1),
                                         ('product_type','Z'), ('torque',np.nan)])
def test_reject(field,value):
    x = partitions()[0][INPUTS].head().copy()
    x[field] = value
    with pytest.raises(ValueError):
        derive(x)


def test_training_only():
    train, valid, _ = partitions()
    model = pipeline(LogisticRegression(max_iter=2000), scale=True)
    model.fit(train[INPUTS], train[TARGET])
    scaler = model['columns'].named_transformers_['numeric']
    before = scaler.mean_.copy()
    assert before[0] == pytest.approx(train.air_temperature.mean())
    x = valid[INPUTS].head()
    assert model[:-1].transform(x).shape == (5,11)
    np.testing.assert_allclose(model.predict_proba(x), model.predict_proba(x[INPUTS[::-1]]))
    np.testing.assert_array_equal(before, scaler.mean_)


def test_metrics():
    result = evaluate([0,0,1,1], np.array([.1,.8,.3,.9]))
    assert result['F1'] == .5
    assert result['FN'] == result['FP'] == 1
