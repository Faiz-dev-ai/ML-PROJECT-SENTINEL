"""Strict, versioned JSON telemetry contract. Joint approval remains pending."""
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


def finite_nonnegative(value: object) -> float:
    if type(value) not in (int, float):
        raise ValueError("expected a finite non-negative JSON number")
    try:
        result = float(value)
    except OverflowError as error:
        raise ValueError("expected a finite non-negative JSON number") from error
    if not math.isfinite(result) or result < 0:
        raise ValueError("expected a finite non-negative JSON number")
    return result


class TelemetryFeatures(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, revalidate_instances="always")

    air_temperature: float
    process_temperature: float
    rotational_speed: float
    torque: float
    tool_wear: float
    product_type: Literal["L", "M", "H"]

    @field_validator(
        "air_temperature", "process_temperature", "rotational_speed", "torque",
        "tool_wear", mode="before"
    )
    @classmethod
    def validate_measurement(cls, value: object) -> float:
        return finite_nonnegative(value)


class TelemetryMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, revalidate_instances="always")

    schema_version: Literal["1.0.0"]
    machine_id: str
    simulation_time: float
    features: TelemetryFeatures

    @field_validator("machine_id")
    @classmethod
    def validate_machine_id(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("machine_id must be non-empty")
        return value

    @field_validator("simulation_time", mode="before")
    @classmethod
    def validate_time(cls, value: object) -> float:
        return finite_nonnegative(value)

    def to_json(self) -> str:
        return self.model_dump_json()


class OperationalSnapshot(BaseModel):
    """Observable dashboard data, kept outside classifier features."""
    model_config = ConfigDict(extra="forbid", frozen=True)

    machine_id: str
    simulation_time: float
    lifecycle: Literal["OFFLINE", "RUNNING", "STOPPING", "FAILED", "MAINTENANCE"]
    active_cutting_minutes: float
    completed_process_cycles: int
    requested_load: float
    commanded_rpm: float
    mechanical_power_w: float
    dataset_wear_minutes: float
