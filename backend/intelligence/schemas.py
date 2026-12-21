"""Provisional F07 wire and API models."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.schemas import Identifier, Number
from simulation.telemetry.schemas import TelemetryMessage


class WireModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")


Mode = Literal["monitoring_only", "autonomous"]
Provenance = Literal["external_service", "test_fixture"]
FeatureName = Literal[
    "air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear", "product_type"
]
Label = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
Reason = Annotated[str, Field(min_length=1, max_length=256, pattern=r"\S")]
UnitScore = Annotated[Number, Field(le=1)]


class Correlation(WireModel):
    request_id: Identifier
    machine_id: Identifier
    sample_id: Annotated[str, Field(min_length=1, max_length=160)]
    simulation_time: Number
    generation: Identifier
    state_revision: int = Field(ge=0)


class InferenceRequest(WireModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    correlation: Correlation
    telemetry: TelemetryMessage

    @model_validator(mode="after")
    def match_telemetry(self):
        if (self.correlation.machine_id != self.telemetry.machine_id
            or self.correlation.simulation_time != self.telemetry.simulation_time):
            raise ValueError("Correlation must match telemetry")
        return self


class CommandEnvelope(WireModel):
    command_id: Identifier
    issued_at: Number
    expires_at: Number

    @model_validator(mode="after")
    def valid_interval(self):
        if self.expires_at < self.issued_at:
            raise ValueError("Command expiry precedes issue")
        return self


class EmptyParameters(WireModel):
    pass


class WarnParameters(WireModel):
    reason: Reason
    severity: Literal["info", "warning"]


class LoadParameters(WireModel):
    target_load: UnitScore


class SpeedParameters(WireModel):
    target_rpm: Annotated[Number, Field(gt=0)]


class ReasonParameters(WireModel):
    reason: Reason


class MaintenanceParameters(ReasonParameters):
    kind: Literal["REPAIR_COOLING", "REPAIR_MECHANICAL", "GENERAL_RECOVERY"]
    duration_seconds: Annotated[Number, Field(gt=0)]


class ReplaceToolParameters(ReasonParameters):
    duration_seconds: Annotated[Number, Field(gt=0)]


class ResumeParameters(LoadParameters, SpeedParameters):
    pass


class Continue(CommandEnvelope):
    command: Literal["CONTINUE"]
    parameters: EmptyParameters


class Warn(CommandEnvelope):
    command: Literal["WARN"]
    parameters: WarnParameters


class ReduceLoad(CommandEnvelope):
    command: Literal["REDUCE_LOAD"]
    parameters: LoadParameters


class AdjustSpeed(CommandEnvelope):
    command: Literal["ADJUST_SPEED"]
    parameters: SpeedParameters


class ControlledShutdown(CommandEnvelope):
    command: Literal["CONTROLLED_SHUTDOWN"]
    parameters: ReasonParameters


class StartMaintenance(CommandEnvelope):
    command: Literal["START_MAINTENANCE"]
    parameters: MaintenanceParameters


class ReplaceTool(CommandEnvelope):
    command: Literal["REPLACE_TOOL"]
    parameters: ReplaceToolParameters


class ResumeOperation(CommandEnvelope):
    command: Literal["RESUME_OPERATION"]
    parameters: ResumeParameters


Command = Annotated[
    Continue | Warn | ReduceLoad | AdjustSpeed | ControlledShutdown | StartMaintenance | ReplaceTool | ResumeOperation,
    Field(discriminator="command"),
]


class Prediction(WireModel):
    schema_version: Literal["1.0.0"]
    correlation: Correlation
    prediction_valid: bool
    predicted_class: Literal["normal", "failure"] | None
    model_score: UnitScore | None
    anomaly_detected: bool
    anomaly_score: UnitScore | None
    risk_level: Literal["low", "medium", "high", "unknown"]
    contributing_features: tuple[FeatureName, ...] = Field(max_length=6)
    model_version: Label
    intervention: Command | None = None

    @model_validator(mode="after")
    def valid_output(self):
        if self.prediction_valid and (self.predicted_class is None or self.model_score is None):
            raise ValueError("Valid predictions require a class and model score")
        if self.anomaly_detected and self.anomaly_score is None:
            raise ValueError("Anomaly detection requires a score")
        if len(set(self.contributing_features)) != len(self.contributing_features):
            raise ValueError("Contributing features must be distinct")
        return self


class ModeRequest(WireModel):
    mode: Mode


class IntegrationStatus(WireModel):
    availability: Literal["unconfigured", "untested", "available", "degraded"]
    mode: Mode
    autonomous_permitted: bool
    provenance: Provenance | None
    last_error: str | None


class AppliedState(WireModel):
    lifecycle: Literal["RUNNING", "STOPPING"]
    requested_load: UnitScore
    commanded_rpm: Number


class InterventionRecord(WireModel):
    correlation: Correlation
    model_version: Label
    provenance: Provenance
    command: Command
    authorized: bool
    outcome: Literal["rejected", "recorded", "executed", "failed"]
    reason: str
    applied_state: AppliedState | None = None


class PredictionRecord(WireModel):
    prediction: Prediction
    provenance: Provenance
    compatibility_warnings: tuple[str, ...]
    disposition: Literal["accepted", "invalid_prediction", "stale_response"]
    intervention: InterventionRecord | None
