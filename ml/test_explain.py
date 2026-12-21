import json
import numpy as np
import pandas as pd
import pytest

from dataset import INPUTS
from explain import shap_values, wire_fields


def test_known_interaction_and_categorical_effect():
    ref = pd.DataFrame([['L', 300, 310, 1000, 10, 0]], columns=INPUTS)
    x = ref.assign(product_type='M', torque=20, tool_wear=1)

    def score(frame):
        return (frame.torque-10)*frame.tool_wear/20 + .1*(frame.product_type=='M')

    base, phi = shap_values(score, x[INPUTS[::-1]], ref)
    assert base == 0
    np.testing.assert_allclose(phi.iloc[0], [.1,0,0,0,.25,.25])
    assert wire_fields(phi.iloc[0]) == {
        'contributing_features': ['torque','tool_wear','product_type']}
    with pytest.raises(ValueError):
        shap_values(score, x.assign(HDF=1), ref)


def test_f07_names_only():
    row = pd.Series(dict.fromkeys(INPUTS, 0.))
    assert wire_fields(row) == {'contributing_features': []}
    row['torque'] = -.4
    row['air_temperature'] = .2
    row['mechanical_power'] = .9
    assert json.loads(json.dumps(wire_fields(row))) == {
        'contributing_features': ['torque','air_temperature']}
