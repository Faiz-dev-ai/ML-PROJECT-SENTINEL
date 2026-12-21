"""Stateful simulation proposals only. Faiz's backend owns execution."""
from dataclasses import dataclass, field
from hashlib import sha256
from math import tau
from threading import Lock
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True, allow_inf_nan=False)


class Policy(Strict):
    clear: float = .15
    warn: float = .25
    high: float = .75
    power_w: float = Field(default=9000., gt=0)
    reduce_after: int = Field(default=3, ge=2)
    stop_after: int = 6
    target_load: float = Field(default=.75, ge=.1, lt=1)
    cooldown: float = Field(default=10., gt=0)
    max_gap: float = Field(default=2., gt=0)
    ttl: float = Field(default=1., gt=0)

    @model_validator(mode='after')
    def validate_order(self):
        if not 0 <= self.clear < self.warn < self.high <= 1 or self.stop_after <= self.reduce_after:
            raise ValueError('Invalid thresholds or persistence')
        return self


class Envelope(Strict):
    command_id: str = Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')
    issued_at: float = Field(ge=0)
    expires_at: float = Field(ge=0)


class Reason(Strict):
    reason: str = Field(min_length=1, max_length=256)


class Notice(Reason):
    severity: Literal['warning'] = 'warning'


class Load(Strict):
    target_load: float = Field(ge=0, le=1)


class Warn(Envelope):
    command: Literal['WARN'] = 'WARN'
    parameters: Notice


class Reduce(Envelope):
    command: Literal['REDUCE_LOAD'] = 'REDUCE_LOAD'
    parameters: Load


class Stop(Envelope):
    command: Literal['CONTROLLED_SHUTDOWN'] = 'CONTROLLED_SHUTDOWN'
    parameters: Reason


@dataclass
class State:
    time: float = -1
    revision: int = -1
    samples: set = field(default_factory=set)
    stage: Literal['clear','watch','reduced','stop_requested'] = 'clear'
    streak: int = 0
    next_change: float = 0
    next_warning: float = 0


RANGES = dict(air_temperature=(295.3,304.5), process_temperature=(305.7,313.8),
              rotational_speed=(1168,2886), torque=(3.8,76.6), tool_wear=(0,253))


class Controller:
    def __init__(self, policy=Policy()):
        self.policy = policy
        self.states = {}
        self.lock = Lock()

    def decide(self, request, prediction):
        c = request.correlation
        with self.lock:
            state = self.states.setdefault((c.generation, c.machine_id), State())
            t = c.simulation_time
            if t <= state.time or c.state_revision < state.revision or c.sample_id in state.samples:
                return 'unknown', None
            if t - state.time > self.policy.max_gap:
                state.streak = 0
            state.time, state.revision = t, c.state_revision
            state.samples.add(c.sample_id)
            if prediction is None or not prediction.prediction_valid or prediction.correlation != c:
                state.streak = 0
                return 'unknown', None
            return self._step(state, request.telemetry.features, prediction)

    def _step(self, state, f, prediction):
        p, t = self.policy, state.time
        score = prediction.model_score
        c = prediction.correlation
        key = f'{c.generation}:{c.machine_id}:{c.sample_id}'
        env = dict(command_id=sha256(key.encode()).hexdigest(), issued_at=t, expires_at=t+p.ttl)
        outside = any(not lo <= getattr(f, k) <= hi for k, (lo, hi) in RANGES.items())
        overloaded = not outside and f.torque * f.rotational_speed * tau / 60 > p.power_w
        state.streak = state.streak + 1 if overloaded and score >= p.high else 0
        if not outside and score <= p.clear and not prediction.anomaly_detected:
            state.stage = 'clear'
        if not outside and score < p.warn and not prediction.anomaly_detected and state.stage == 'clear':
            return 'low', None

        risk = 'unknown' if outside else ('high' if score >= p.high else 'medium')
        if state.stage == 'stop_requested':
            return risk, None
        if state.stage == 'reduced' and state.streak >= p.stop_after and t >= state.next_change:
            state.stage = 'stop_requested'
            state.next_change = t + p.cooldown
            return risk, Stop(**env, parameters=Reason(reason='Persistent high score and high power'))
        if state.stage == 'watch' and state.streak >= p.reduce_after and t >= state.next_change:
            state.stage = 'reduced'
            state.next_change = t + p.cooldown
            return risk, Reduce(**env, parameters=Load(target_load=p.target_load))
        if state.stage == 'clear':
            state.stage = 'watch'
        if t >= state.next_warning and state.stage == 'watch':
            state.next_warning = t + p.cooldown
            reason = 'Outside AI4I ranges' if outside else 'Review unusual or elevated readings'
            return risk, Warn(**env, parameters=Notice(reason=reason))
        return risk, None
