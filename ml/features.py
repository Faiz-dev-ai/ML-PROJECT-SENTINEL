import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from dataset import INPUTS

NUMERIC = INPUTS[1:] + ['temperature_difference', 'omega', 'mechanical_power']


def derive(frame):
    if set(frame.columns) != set(INPUTS) or len(frame.columns) != len(INPUTS):
        raise ValueError('Expected exactly six telemetry fields')
    if not frame.product_type.isin(['L','M','H']).all():
        raise ValueError('Invalid product type')
    result = frame.copy()
    if not np.isfinite(result[INPUTS[1:]].to_numpy(dtype=float)).all():
        raise ValueError('Missing or non-finite telemetry')
    result['temperature_difference'] = result.process_temperature - result.air_temperature
    result['omega'] = result.rotational_speed * (2*np.pi/60)
    result['mechanical_power'] = result.torque * result.omega
    return result


def pipeline(model, scale=False):
    columns = ColumnTransformer([
        ('numeric', StandardScaler() if scale else 'passthrough', NUMERIC),
        ('grade', OneHotEncoder(categories=[['L','M','H']], sparse_output=False),
         ['product_type'])
    ])
    return Pipeline([('physics', FunctionTransformer(derive)),
                     ('columns', columns), ('classifier', model)])
