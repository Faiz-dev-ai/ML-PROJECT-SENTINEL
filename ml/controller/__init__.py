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


class Identity(Strict):
    machine_id: str
    generation: str
    state_revision: int = Field(ge=0)
    sample_id: str
    request_id: str

    def matches(self, c):
        return all(getattr(self, k) == getattr(c, k) for k in Identity.model_fields)


class Context(Identity):
    simulation_time: float = Field(ge=0)
    requested_load: float = Field(ge=0, le=1)
    commanded_rpm: float = Field(ge=0)
    lifecycle: Literal['RUNNING','STOPPING','FAILED','OFFLINE','MAINTENANCE']


class Receipt(Identity):
    command_id: str
    outcome: Literal['executed','rejected','expired','unknown']
    event_time: float = Field(ge=0)
    result_revision: int = Field(ge=0)
    applied_load: float | None = Field(default=None, ge=0, le=1)
    applied_rpm: float | None = Field(default=None, ge=0)


@dataclass
class Action:
    command: Reduce | Stop
    origin: Context
    status: Literal['proposed','pending','executed','rejected','expired','unknown'] = 'proposed'
    receipt: Receipt | None = None


@dataclass
class State:
    time: float = -1
    revision: int = -1
    samples: set = field(default_factory=set)
    stage: Literal['clear','watch','reduced','stopped'] = 'clear'
    action: Action | None = None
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

    def dispatched(self, generation, machine_id, command_id):
        with self.lock:
            state = self.states.get((generation,machine_id))
            action = state.action if state else None
            if (action and action.status == 'proposed' and action.command.command_id == command_id
                    and action.origin.state_revision == state.revision
                    and action.origin.simulation_time == state.time):
                action.status = 'pending'
                return True
            return False

    def receive(self, receipt: Receipt):
        """Internal draft only. Only an authoritative receipt confirms execution."""
        with self.lock:
            state = self.states.get((receipt.generation, receipt.machine_id))
            a = state.action if state else None
            if not a or not receipt.matches(a.origin) or receipt.command_id != a.command.command_id:
                return False
            if a.status not in ('pending','unknown') or receipt.event_time < a.command.issued_at:
                return False
            if receipt.result_revision < a.origin.state_revision:
                return False
            if receipt.outcome == 'executed':
                if (receipt.event_time > a.command.expires_at or
                        receipt.result_revision <= a.origin.state_revision or
                        receipt.applied_load is None or receipt.applied_rpm is None):
                    return False
                if isinstance(a.command, Reduce):
                    if (receipt.applied_load != a.command.parameters.target_load or
                            receipt.applied_rpm <= 0):
                        return False
                    state.stage = 'reduced'
                else:
                    state.stage = 'stopped'
            elif receipt.outcome == 'expired' and receipt.event_time < a.command.expires_at:
                return False
            if a.receipt == receipt:
                return False
            a.status, a.receipt = receipt.outcome, receipt
            state.revision = max(state.revision,receipt.result_revision)
            state.streak = 0
            state.next_change = max(state.next_change,receipt.event_time+self.policy.cooldown)
            return True

    def decide(self, request, prediction, context: Context | None = None):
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
            action = state.action
            if action and t > action.command.expires_at:
                if action.status == 'proposed':
                    action.status = 'expired'
                elif action.status == 'pending':
                    action.status = 'unknown'
            if context and (not context.matches(c) or context.simulation_time != t or
                            context.lifecycle != 'RUNNING' or context.commanded_rpm <= 0 or
                            context.requested_load <= 0):
                state.streak = 0
                return 'unknown', None
            if prediction is None or not prediction.prediction_valid or prediction.correlation != c:
                state.streak = 0
                return 'unknown', None
            return self._step(state, request.telemetry.features, prediction, context)

    def _step(self, state, f, prediction, context):
        p, t = self.policy, state.time
        score = prediction.model_score
        c = prediction.correlation
        key = f'{c.generation}:{c.machine_id}:{c.sample_id}'
        env = dict(command_id=sha256(key.encode()).hexdigest(), issued_at=t, expires_at=t+p.ttl)
        outside = any(not lo <= getattr(f, k) <= hi for k, (lo, hi) in RANGES.items())
        overloaded = not outside and f.torque * f.rotational_speed * tau / 60 > p.power_w
        a = state.action
        if a and a.status in ('proposed','pending','unknown'):
            state.streak = 0
            return 'unknown', None
        if state.stage == 'stopped':
            return 'unknown', None
        if state.stage == 'reduced' and (not context or not a or not a.receipt or
                a.status != 'executed' or context.requested_load != a.receipt.applied_load):
            state.streak = 0
            state.stage = 'watch'
        state.streak = state.streak + 1 if context and overloaded and score >= p.high else 0
        if not outside and score <= p.clear and not prediction.anomaly_detected:
            state.stage = 'clear'
        if not outside and score < p.warn and not prediction.anomaly_detected and state.stage == 'clear':
            return 'low', None

        risk = 'unknown' if outside else ('high' if score >= p.high else 'medium')
        command = None
        if context and state.stage == 'reduced' and state.streak >= p.stop_after and t >= state.next_change:
            command = Stop(**env, parameters=Reason(reason='Persistent high score and high power'))
        if (context and state.stage == 'watch' and state.streak >= p.reduce_after
                and t >= state.next_change and p.target_load < context.requested_load):
            command = Reduce(**env, parameters=Load(target_load=p.target_load))
        if command:
            state.action = Action(command,context)
            state.next_change = t + p.cooldown
            return risk, command
        if state.stage == 'clear':
            state.stage = 'watch'
        if t >= state.next_warning and state.stage == 'watch':
            state.next_warning = t + p.cooldown
            reason = 'Outside AI4I ranges' if outside else 'Review unusual or elevated readings'
            return risk, Warn(**env, parameters=Notice(reason=reason))
        return risk, None
