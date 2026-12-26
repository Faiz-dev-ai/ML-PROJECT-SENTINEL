"""F08 REST and stream payloads."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from backend.schemas import Identifier, Number, RequestModel
from backend.intelligence.schemas import IntegrationStatus, PredictionRecord
from simulation.machines.machine import Lifecycle

RecordKind = Literal["telemetry", "prediction", "intervention", "event"]


class PlaybackRequest(RequestModel):
    speed: Annotated[Number, Field(ge=.1, le=16)] | None = None
    step_seconds: Annotated[Number, Field(ge=.01)] | None = None
    inference_interval: Annotated[Number, Field(ge=.01, le=3600)] | None = None
    inference_enabled: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def supplied_fields(self):
        if not self.model_fields_set or any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Supply at least one playback setting without null values")
        return self


class PlaybackStatus(BaseModel):
    playing: bool
    speed: float
    step_seconds: float
    simulation_time: float
    generation: str
    inference_enabled: bool
    inference_interval: float
    inference_in_flight: bool
    inference_status: str
    last_error: str | None


class HistoryQuery(RequestModel):
    after: int = Field(default=0, ge=0, le=2**63 - 1)
    limit: int = Field(default=100, ge=1, le=200)
    machine_id: Identifier | None = None
    generation: Identifier | None = None
    from_time: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None
    to_time: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def ordered_range(self):
        if self.from_time is not None and self.to_time is not None and self.from_time > self.to_time:
            raise ValueError("from_time must be at or before to_time")
        return self


class PageQuery(RequestModel):
    after: int = Field(default=0, ge=0, le=2**63 - 1)
    limit: int = Field(default=100, ge=1, le=200)


class Run(BaseModel):
    id: int
    run_id: str
    started_at: str
    ended_at: str | None


class Generation(BaseModel):
    id: int
    generation: str
    run_id: str
    started_at: str
    reason: Literal["startup", "reset"]


class HistoryRecord(BaseModel):
    id: int
    generation: str
    machine_id: str
    kind: RecordKind
    simulation_time: float
    payload: dict


class RunPage(BaseModel):
    items: list[Run]
    next_after: int | None


class GenerationPage(BaseModel):
    items: list[Generation]
    next_after: int | None


class HistoryPage(BaseModel):
    items: list[HistoryRecord]
    next_after: int | None


class LiveMachine(BaseModel):
    machine_id: str
    lifecycle: Lifecycle
    actual_rpm: float
    commanded_rpm: float
    operating_load: float
    torque_nm: float | None
    mechanical_power_w: float | None
    process_temperature_k: float
    ambient_temperature_k: float
    tool_wear_minutes: float
    active_cutting_minutes: float
    completed_cycles: int = Field(ge=0)
    physics_sample_time_seconds: Number | None
    fault_active: bool
    maintenance_active: bool
    latest_prediction: PredictionRecord | None


class LiveState(BaseModel):
    run_id: str
    generation: str
    simulation_time: float
    scheduler: PlaybackStatus
    intelligence: IntegrationStatus
    machines: list[LiveMachine]


class StreamMessage(BaseModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    type: Literal["snapshot", "update", "resync"]
    sequence: int
    history_cursor: int
    state: LiveState
    records: list[HistoryRecord]


HEARTBEAT_SUBPROTOCOL = "sentinel.heartbeat.v1"


class StreamHeartbeat(BaseModel):
    """Reports the last transmitted state sequence without changing it."""

    schema_version: Literal["1.0.0"] = "1.0.0"
    type: Literal["heartbeat"] = "heartbeat"
    sequence: int = Field(ge=1)
