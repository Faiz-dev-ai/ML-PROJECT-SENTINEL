"""F07-compatible monitoring service. Run from ml with python -m uvicorn api:app."""
from contextlib import asynccontextmanager
import logging
import os
from time import monotonic
from typing import Annotated, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from anomaly import detect
from bundle import load_bundle
from dataset import INPUTS
from explain import shap_values, wire_fields
from controller import Controller, Policy, Warn, Reduce, Stop

Identifier = Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')]
Number = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Score = Annotated[Number, Field(le=1)]
Feature = Literal['air_temperature','process_temperature','rotational_speed',
                  'torque','tool_wear','product_type']


class Wire(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)


class Features(Wire):
    air_temperature: Number
    process_temperature: Number
    rotational_speed: Number
    torque: Number
    tool_wear: Number
    product_type: Literal['L','M','H']


class Correlation(Wire):
    request_id: Identifier
    machine_id: Identifier
    sample_id: str = Field(min_length=1, max_length=160)
    simulation_time: Number
    generation: Identifier
    state_revision: int = Field(ge=0)


class Telemetry(Wire):
    schema_version: Literal['1.0.0']
    machine_id: Identifier
    simulation_time: Number
    features: Features


class InferenceRequest(Wire):
    schema_version: Literal['1.0.0'] = '1.0.0'
    correlation: Correlation
    telemetry: Telemetry

    @model_validator(mode='after')
    def consistent(self):
        c, t = self.correlation, self.telemetry
        if c.machine_id != t.machine_id or c.simulation_time != t.simulation_time:
            raise ValueError('Machine ID and simulation time must match correlation')
        return self


class Prediction(Wire):
    schema_version: Literal['1.0.0'] = '1.0.0'
    correlation: Correlation
    prediction_valid: bool
    predicted_class: Literal['normal','failure']
    model_score: Score
    anomaly_detected: bool
    anomaly_score: Score
    risk_level: Literal['unknown','low','medium','high'] = 'unknown'
    contributing_features: list[Feature] = Field(max_length=6)
    model_version: str
    intervention: Warn | Reduce | Stop | None = None


def infer(bundle, request):
    frame = pd.DataFrame([request.telemetry.features.model_dump()])[INPUTS]

    def score(x):
        return bundle['classifier'].predict_proba(x)[:, 1]

    value = float(score(frame)[0])
    result = detect(bundle['detector'], frame, bundle['anomaly_threshold']).iloc[0]
    _, effects = shap_values(score, frame, bundle['background'])
    return Prediction(correlation=request.correlation, prediction_valid=True,
                      predicted_class='failure' if value >= bundle['threshold'] else 'normal',
                      model_score=value, anomaly_detected=bool(result.is_anomaly),
                      anomaly_score=float(result.anomaly_score), model_version=bundle['version'],
                      **wire_fields(effects.iloc[0]))


@asynccontextmanager
async def lifespan(app):
    app.state.bundle = load_bundle()
    app.state.controller = None
    if os.getenv('SENTINEL_ML_PROPOSALS') == '1':
        app.state.controller = Controller(Policy.model_validate_json(
            os.getenv('SENTINEL_ML_POLICY', '{}')))
    yield
    del app.state.bundle


app = FastAPI(title='SENTINEL ML', lifespan=lifespan)


@app.get('/health')
def health():
    return {'status':'ready', 'model_version':app.state.bundle['version']}


@app.get('/model/info')
def info():
    bundle = app.state.bundle
    return {'schema_version':'1.0.0', 'model_version':bundle['version'],
            'features':INPUTS, 'classifier':'RandomForest + isotonic',
            'threshold':bundle['threshold'], 'detector':'IsolationForest',
            'anomaly_threshold':bundle['anomaly_threshold'],
            'mode':'proposals' if app.state.controller else 'monitoring_only'}


@app.post('/predict')
def predict(request: InferenceRequest) -> Prediction:
    controller = app.state.controller
    started = monotonic()
    try:
        prediction = infer(app.state.bundle, request)
        if not controller:
            return prediction
        if monotonic() - started >= 2:
            raise TimeoutError('F07 response deadline exceeded')
        risk, command = controller.decide(request, prediction)
        return prediction.model_copy(update=dict(risk_level=risk, intervention=command))
    except Exception as exc:
        if controller:
            controller.decide(request, None)
        logging.exception('Inference failed')
        raise HTTPException(503, 'Prediction unavailable') from exc
