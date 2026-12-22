"""Exercise actual HTTP on a temporary loopback port with a real bundle."""
import json
from pathlib import Path
import socket
from threading import Thread
import time

import httpx
import pytest
import uvicorn

import api
from dataset import INPUTS

HERE = Path(__file__).parent


@pytest.fixture(scope='module')
def client():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        server = uvicorn.Server(uvicorn.Config(api.app, log_level='error'))
        thread = Thread(target=server.run, kwargs={'sockets':[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started or not thread.is_alive():
                    break
                time.sleep(.05)
            assert server.started, 'Run python bundle.py before API tests'
            with httpx.Client(base_url=f'http://127.0.0.1:{sock.getsockname()[1]}',
                              trust_env=False, timeout=5) as session:
                yield session
        finally:
            server.should_exit = True
            thread.join(5)


@pytest.fixture
def payload():
    return json.loads((HERE/'sample_request.json').read_text())


def test_service(client, payload):
    assert client.get('/health').json()['status'] == 'ready'
    info = client.get('/model/info').json()
    assert info['threshold'] == .25
    example = json.loads((HERE/'docs/h09_local.json').read_text())
    times = []
    for i in range(10):
        if i % 2:
            payload['telemetry']['features'] = example['features']
        else:
            payload['telemetry']['features'] = json.loads(
                (HERE/'sample_request.json').read_text())['telemetry']['features']
        payload['correlation']['request_id'] = f'request_{i}'
        start = time.perf_counter()
        response = client.post('/predict', json=payload)
        times.append(time.perf_counter()-start)
        assert response.status_code == 200, response.text
        result = response.json()
        if i < 2:
            print(result)
        assert result['correlation'] == payload['correlation']
        assert result['prediction_valid'] and result['intervention'] is None
        assert result['model_version'] == info['model_version']
        assert 0 <= result['anomaly_score'] <= 1
        assert result['anomaly_detected'] == (result['anomaly_score'] > info['anomaly_threshold'])
        names = result['contributing_features']
        assert len(names) == len(set(names)) and set(names) <= set(INPUTS)
        if i % 2:
            assert result['model_score'] == pytest.approx(example['model_score'])
            assert names == example['f07_fragment']['contributing_features']
            assert result['predicted_class'] == 'failure'
        else:
            assert result['predicted_class'] == 'normal'
    print('Loopback seconds:', times)


@pytest.mark.parametrize('field,value', [('torque',-1),('torque',True),('tool_wear','6'),
                                         ('product_type','Z'), ('HDF',0)])
def test_reject_features(client, payload, field, value):
    payload['telemetry']['features'][field] = value
    assert client.post('/predict', json=payload).status_code == 422


def test_invalid_envelope(client, payload):
    for patch in [{'machine_id':'other'}, {'simulation_time':7}, {'schema_version':'2.0.0'}]:
        bad = dict(payload, telemetry={**payload['telemetry'], **patch})
        assert client.post('/predict', json=bad).status_code == 422
    del payload['telemetry']['features']['torque']
    assert client.post('/predict', json=payload).status_code == 422


def test_unavailable(client, payload, monkeypatch):
    monkeypatch.setitem(api.app.state.bundle, 'classifier', None)
    assert client.post('/predict', json=payload).status_code == 503


def test_real_proposals(client, payload, monkeypatch):
    monkeypatch.setattr(api.app.state, 'controller', api.Controller())
    payload['telemetry']['features'].update(rotational_speed=1600, torque=60)
    commands = []
    for t in range(3):
        payload['correlation'].update(simulation_time=t, sample_id=f's{t}',
                                      state_revision=t, request_id=f'r{t}')
        payload['telemetry']['simulation_time'] = t
        result = client.post('/predict', json=payload).json()
        assert result['correlation'] == payload['correlation']
        commands.append((result['intervention'] or {}).get('command'))
    # Legacy F07 carries no authoritative load or execution context.
    assert commands == ['WARN', None, None], result
