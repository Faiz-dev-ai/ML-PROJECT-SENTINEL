"""Paired F07 simulation trials on loopback, no changes to the deployed service."""
from pathlib import Path
import socket
import sys
import time
from threading import Thread

import joblib
import pandas as pd
import uvicorn
from fastapi import FastAPI

import api
import candidates
from controller import Controller
from investigate import engineered

SHA = '73ae54767b31ad58bbfb387cc5e4fbb50bca27cf'
ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT/'artifacts'/'faiz'/('ML-PROJECT-SENTINEL-'+SHA)
if not (SNAPSHOT/'backend/realtime/history.py').is_file():
    raise RuntimeError('Install the pinned F10 snapshot per H12.md')
sys.path.insert(0,str(SNAPSHOT))
from backend.realtime.history import HistoryStore
from backend.realtime.models import HistoryQuery
from backend.config import Settings, IntelligenceSettings
from backend.services.simulation import SimulationService
from backend.intelligence.service import IntegrationService
from backend.intelligence.client import HTTPIntelligenceClient
from backend.schemas import ControlsRequest, FaultRequest, StepRequest

MACHINE = 'machine_001'
CASES = {'normal':(.5,None,0), 'high_load':(.95,None,0),
         'overload':(.5,'OVERLOAD',.9), 'cooling':(.5,'COOLING',.8),
         'tool':(.8,'TOOL',.6), 'rotation':(.5,'ROTATIONAL',.6)}
HORIZON = 160


class Adapter:
    def __init__(self, model):
        self.model = model

    def predict_proba(self, x):
        # Accumulate SHAP expectations in float64 even for XGBoost float32 scores.
        return self.model.predict_proba(engineered(x)).astype(float)


def service(name, bundle, weighted):
    app = FastAPI()
    model = weighted['models'][name]
    model.set_params(n_jobs=1)
    local = dict(bundle, classifier=Adapter(model), threshold=weighted['cuts'][name],
                 version='weighted-v1-'+name)
    controller = Controller()

    @app.post('/predict')
    def predict(request: api.InferenceRequest) -> api.Prediction:
        pred = api.infer(local,request)
        risk, command = controller.decide(request,pred)
        return pred.model_copy(update=dict(risk_level=risk, intervention=command))
    return app


def trial(case, arm, origin, trace):
    load, fault, severity = CASES[case]
    settings = IntelligenceSettings(base_url=origin, endpoint='/'+arm+'/predict', allow_autonomous=False)
    history = HistoryStore(':memory:')
    sim = SimulationService(Settings(machine_count=1, intelligence=settings), history=history)
    expected = []
    integration = None
    if origin:
        integration = IntegrationService(sim, settings, HTTPIntelligenceClient(settings))
    sim.execute('controls', MACHINE, ControlsRequest(load=load))
    if fault:
        sim.execute('faults', MACHINE, FaultRequest(fault_id='injected',kind=fault,
                    severity=severity,injection_time=20.))
    sim.execute('start', MACHINE)
    for t in range(2,HORIZON+1,2):
        sim.execute('step', request=StepRequest(seconds=2))
        state = sim.read(MACHINE)
        sample = sim.read(MACHINE,telemetry=True)
        row = dict(case=case,arm=arm,second=t,state=state.observation.lifecycle.value,
                   cycles=state.completed_cycles,eligible=sample.inference.eligible,
                   **sample.payload.features.model_dump())
        if integration and sample.inference.eligible:
            start = time.perf_counter()
            record = integration.infer(MACHINE)
            assert record.disposition == 'accepted'
            p, action = record.prediction, record.intervention
            expected.append(record.model_dump(mode='json'))
            assert not action or (not action.authorized and action.reason=='monitoring_only')
            row.update(ms=(time.perf_counter()-start)*1000,score=p.model_score,
                       alert=p.predicted_class=='failure',anomaly=p.anomaly_detected,
                       risk=p.risk_level,command=action.command.command if action else '',
                       outcome=action.outcome if action else '', reason=action.reason if action else '')
        trace.append(row)
    query = HistoryQuery(machine_id=MACHINE, generation=sim.generation, limit=200)
    assert [r['payload'] for r in history.records(query,'prediction')] == expected
    assert [r['payload'] for r in history.records(query,'intervention')] == [
        p['intervention'] for p in expected if p['intervention']]
    if integration:
        integration.close()
    sim.close()
    history.close()
    print(case,arm,row['state'],row['cycles'],flush=True)


def main():
    bundle = api.load_bundle()
    weighted = joblib.load(candidates.PATH)
    trace = []
    app = FastAPI()
    for name in ['Forest','XGBoost']:
        app.mount('/'+name,service(name,bundle,weighted))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        origin = f'http://127.0.0.1:{sock.getsockname()[1]}'
        server = uvicorn.Server(uvicorn.Config(app,log_level='error'))
        thread = Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            for case in CASES:
                for arm in ['Baseline','Forest','XGBoost']:
                    trial(case,arm,None if arm=='Baseline' else origin,trace)
                    pd.DataFrame(trace).to_csv(ROOT/'artifacts'/'h12_monitoring.csv',index=False)
        finally:
            server.should_exit=True
            thread.join(5)


if __name__ == '__main__':
    main()
