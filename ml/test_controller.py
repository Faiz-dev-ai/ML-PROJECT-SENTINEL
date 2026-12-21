import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from fastapi.encoders import jsonable_encoder

import api
from controller import Controller, Policy


def sample(t, score=.9, anomaly=False, machine='m', gen='g', **changes):
    data = json.loads(Path(__file__).with_name('sample_request.json').read_text())
    data['correlation'].update(simulation_time=t, sample_id=f's{t}', generation=gen,
                               machine_id=machine, state_revision=t)
    data['telemetry'].update(simulation_time=t, machine_id=machine)
    data['telemetry']['features'].update(rotational_speed=1600, torque=60)
    data['telemetry']['features'].update(changes)
    req = api.InferenceRequest.model_validate(data)
    pred = api.Prediction(correlation=req.correlation, prediction_valid=True,
                          predicted_class='failure' if score >= .25 else 'normal',
                          model_score=score, anomaly_detected=anomaly, anomaly_score=.55,
                          contributing_features=['torque'], model_version='demo')
    return req, pred


def test_sequence_and_cooldown():
    engine = Controller()
    commands = []
    for t in range(20):
        _, cmd = engine.decide(*sample(t))
        if cmd:
            commands.append((t, cmd.command))
            assert cmd.issued_at == t and cmd.expires_at == t+1
            assert len(cmd.command_id) == 64
            if t == 2:
                assert cmd.parameters.target_load == .75
    assert commands == [(0,'WARN'), (2,'REDUCE_LOAD'), (12,'CONTROLLED_SHUTDOWN')]


def test_isolation_and_replays():
    engine = Controller()
    for t in (1,2):
        engine.decide(*sample(t))
    for t in (2,1):
        assert engine.decide(*sample(t)) == ('unknown', None)
    for kwargs in [dict(machine='b'), dict(gen='b')]:
        assert engine.decide(*sample(3, **kwargs))[1].command == 'WARN'
    assert engine.decide(*sample(3))[1].command == 'REDUCE_LOAD'


@pytest.mark.parametrize('kwargs', [dict(score=.05,anomaly=True), dict(torque=80),
                                   dict(torque=10), dict(score=.4)])
def test_no_escalation(kwargs):
    engine = Controller()
    for t in range(16):
        risk, cmd = engine.decide(*sample(t, **kwargs))
        assert cmd is None or cmd.command == 'WARN'
        if kwargs.get('torque') == 80:
            assert risk == 'unknown'


def test_gap_failure_and_hysteresis():
    engine = Controller()
    engine.decide(*sample(1))
    assert engine.decide(*sample(2,score=.2))[0] == 'medium'
    assert engine.decide(*sample(3,score=.1)) == ('low', None)
    for t in (4,5,9,10):
        assert engine.decide(*sample(t))[1] is None
    assert engine.decide(sample(11)[0], None) == ('unknown',None)
    assert engine.decide(*sample(12))[1].command == 'WARN'
    assert engine.decide(*sample(13))[1] is None


def test_policy():
    with pytest.raises(ValidationError):
        Policy(clear=.4)
    with pytest.raises(ValidationError):
        Policy(stop_after=2)


def test_api_proposal(monkeypatch):
    monkeypatch.setattr(api.app.state, 'controller', Controller(), raising=False)
    monkeypatch.setattr(api.app.state, 'bundle', {}, raising=False)
    for t in range(3):
        req, pred = sample(t)
        monkeypatch.setattr(api, 'infer', lambda bundle, request: pred)
        result = jsonable_encoder(api.predict(req))
    assert result['correlation'] == req.correlation.model_dump()
    cmd = result['intervention']
    assert set(cmd) == {'command_id','command','parameters','issued_at','expires_at'}
    assert cmd['parameters'] == {'target_load':.75}
    assert result['risk_level'] == 'high'
