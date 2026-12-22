import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from fastapi.encoders import jsonable_encoder

import api
from controller import Controller, Policy, Context, Receipt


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


def contextual(engine,t,load=.95,**kwargs):
    req,pred = sample(t,**kwargs)
    context = Context(**req.correlation.model_dump(),requested_load=load,
                      commanded_rpm=1600,lifecycle='RUNNING')
    return engine.decide(req,pred,context)


def feedback(command, outcome='executed', **updates):
    c = sample(2)[0].correlation.model_dump(exclude={'simulation_time'})
    c.update(command_id=command.command_id,outcome=outcome,event_time=3.,
             result_revision=3,applied_load=.75,applied_rpm=1600.)
    return Receipt(**{**c,**updates})


def test_sequence_and_cooldown():
    engine = Controller()
    commands = []
    for t in range(20):
        _, cmd = contextual(engine,t,.95 if t<=2 else .75)
        if cmd:
            commands.append((t, cmd.command))
            assert cmd.issued_at == t and cmd.expires_at == t+1
            assert len(cmd.command_id) == 64
            if t == 2:
                assert cmd.parameters.target_load == .75
                assert engine.dispatched('g','m',cmd.command_id)
                assert engine.receive(feedback(cmd))
            if t == 13:
                assert engine.dispatched('g','m',cmd.command_id)
                assert engine.receive(feedback(cmd,sample_id='s13',state_revision=13,
                                               event_time=13.,result_revision=14))
                assert engine.states['g','m'].stage == 'stopped'
    assert commands == [(0,'WARN'), (2,'REDUCE_LOAD'), (13,'CONTROLLED_SHUTDOWN')]


def test_isolation_and_replays():
    engine = Controller()
    for t in (1,2):
        contextual(engine,t)
    for t in (2,1):
        assert engine.decide(*sample(t)) == ('unknown', None)
    for kwargs in [dict(machine='b'), dict(gen='b')]:
        assert engine.decide(*sample(3, **kwargs))[1].command == 'WARN'
    assert contextual(engine,3)[1].command == 'REDUCE_LOAD'


@pytest.mark.parametrize('kwargs', [dict(score=.05,anomaly=True), dict(torque=80),
                                   dict(torque=10), dict(score=.4)])
def test_no_escalation(kwargs):
    engine = Controller()
    for t in range(16):
        risk, cmd = contextual(engine,t, **kwargs)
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
    assert result['intervention'] is None
    assert result['risk_level'] == 'high'


@pytest.mark.parametrize('load',[.2,.75])
def test_cannot_increase_or_repeat_load(load):
    engine = Controller()
    for t in range(20):
        cmd = contextual(engine,t,load)[1]
        assert not cmd or cmd.command=='WARN'


def proposed():
    engine = Controller()
    for t in range(3):
        cmd = contextual(engine,t)[1]
    state = engine.states['g','m']
    assert state.stage=='watch' and state.action.status=='proposed'
    return engine,state,cmd


@pytest.mark.parametrize('outcome',['expired','rejected','unknown'])
def test_unconfirmed(outcome):
    engine,state,cmd = proposed()
    assert engine.dispatched('g','m',cmd.command_id)
    assert state.action.status=='pending'
    receipt = feedback(cmd,outcome,applied_load=None,applied_rpm=None)
    assert engine.receive(receipt)
    assert not engine.receive(receipt)
    assert state.stage=='watch' and state.action.status==outcome
    for t in range(3,20):
        new = contextual(engine,t)[1]
        assert not new or new.command != 'CONTROLLED_SHUTDOWN'


def test_receipt_correlation_and_timeout():
    engine,state,cmd = proposed()
    assert engine.dispatched('g','m',cmd.command_id)
    for patch in [dict(generation='other'),dict(machine_id='b'),dict(sample_id='other'),
                  dict(request_id='other'),dict(command_id='other'),dict(state_revision=1),
                  dict(result_revision=2),dict(applied_load=.96),dict(event_time=4.)]:
        assert not engine.receive(feedback(cmd,**patch))
    for t in range(4,18):
        assert contextual(engine,t)[1] is None
    assert state.action.status=='unknown'
    assert engine.receive(feedback(cmd))
    assert not engine.receive(feedback(cmd))
    assert state.stage=='reduced'
    assert contextual(engine,18,.95)[1].command == 'WARN'
    assert state.stage=='watch'


def test_unsent_expiry_and_generation():
    engine,state,cmd = proposed()
    contextual(engine,5)
    assert state.action.status=='expired'
    assert not engine.dispatched('g','m',cmd.command_id)
    assert contextual(engine,0,gen='new')[1].command=='WARN'


def test_invalid_context_breaks_streak():
    engine = Controller()
    contextual(engine,0)
    contextual(engine,1)
    req,pred = sample(2)
    context = Context(**req.correlation.model_dump(),requested_load=.95,
                      commanded_rpm=1600,lifecycle='STOPPING')
    assert engine.decide(req,pred,context) == ('unknown',None)
    assert contextual(engine,3)[1] is None
