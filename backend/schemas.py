from typing import Annotated, Literal
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from simulation.telemetry.schemas import finite_nonnegative, TelemetryMessage
from simulation.telemetry.compatibility import CompatibilityAssessment
from simulation.telemetry.eligibility import InferenceEligibility
from simulation.machines.machine import MachineSnapshot

Number = Annotated[float, Field(ge=0), BeforeValidator(finite_nonnegative)]
Identifier = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StepRequest(RequestModel):
    seconds: Number = Field(json_schema_extra={"examples": [2.0]})


class ControlsRequest(RequestModel):
    load: Annotated[Number, Field(le=1)] | None = None
    rpm: Number | None = None

    @model_validator(mode="after")
    def supplied(self):
        if not self.model_fields_set or any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("supply load or rpm with numerical values")
        return self


class FaultRequest(RequestModel):
    fault_id: Identifier
    kind: Literal["COOLING", "OVERLOAD", "ROTATIONAL", "TOOL"]
    severity: Annotated[Number, Field(le=1)]
    injection_time: Number
    progression_rate: Number = 0.0


class MaintenanceRequest(RequestModel):
    kind: Literal["REPLACE_TOOL", "REPAIR_COOLING", "REPAIR_MECHANICAL", "GENERAL_RECOVERY"]
    duration_seconds: Annotated[Number, Field(gt=0)]


class MachineView(BaseModel):
    observation: MachineSnapshot
    product_type: Literal["L", "M", "H"]
    dataset_wear_minutes: float
    completed_cycles: int
    simulation_time: float


class SimulationView(BaseModel):
    simulation_time: float
    machines: list[MachineView]


class TelemetryView(BaseModel):
    cached: Literal[True] = True
    simulation_time: float
    payload: TelemetryMessage
    compatibility: CompatibilityAssessment
    inference: InferenceEligibility


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
