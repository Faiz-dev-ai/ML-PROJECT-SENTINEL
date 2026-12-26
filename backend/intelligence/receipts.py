"""Internal F07-B data. These models are not registered as HTTP schemas."""
from typing import Literal

from pydantic import Field, model_validator

from backend.schemas import Identifier, Number
from .schemas import Correlation, Label, UnitScore, WireModel


Lifecycle = Literal["OFFLINE", "RUNNING", "STOPPING", "FAILED", "MAINTENANCE"]


class OperationalContext(WireModel):
    machine_id: Identifier
    generation: Identifier
    state_revision: int = Field(ge=0)
    simulation_time: Number
    sample_id: str = Field(min_length=1, max_length=160)
    requested_load: UnitScore
    commanded_rpm: Number
    lifecycle: Lifecycle
    controller_session_id: Identifier | None = None
    last_acked_receipt_id: Identifier | None = None


class ReceiptState(WireModel):
    lifecycle: Lifecycle
    requested_load: UnitScore
    commanded_rpm: Number
    actual_rpm: Number


class ExecutionReceipt(WireModel):
    receipt_id: Identifier
    controller_session_id: Identifier
    correlation: Correlation
    command_id: Identifier
    outcome: Literal["executed", "rejected", "expired", "failed", "recorded"]
    reason: Label
    applied_at_simulation_time: Number | None
    result_generation: Identifier
    result_revision: int = Field(ge=0)
    applied_state: ReceiptState | None

    @model_validator(mode="after")
    def consistent_result(self):
        origin = self.correlation
        if self.result_generation != origin.generation or self.result_revision < origin.state_revision:
            raise ValueError("receipt must describe the originating generation and a current revision")
        if self.outcome == "executed":
            if (self.applied_state is None or self.applied_at_simulation_time is None
                    or self.applied_at_simulation_time < origin.simulation_time
                    or self.result_revision <= origin.state_revision):
                raise ValueError("execution requires applied state, time and a newer revision")
        elif self.applied_state is not None or self.applied_at_simulation_time is not None:
            raise ValueError("only execution carries applied state and time")
        return self


class ReceiptAcknowledgement(WireModel):
    receipt_id: Identifier
    disposition: Literal["accepted", "duplicate"]
