"""Internal ground truth; do not export as ML features."""
from dataclasses import dataclass

from .definitions import FaultSpec, FaultStatus


@dataclass(frozen=True)
class FaultState:
    spec: FaultSpec
    severity: float
    status: FaultStatus


@dataclass(frozen=True)
class FailureMeasurements:
    """Model values at detection, before drive output is zeroed."""
    rpm: float
    torque_nm: float
    mechanical_power_w: float
    process_temperature_k: float
    ambient_temperature_k: float
    dataset_wear_minutes: float
    active_cutting_minutes: float


@dataclass(frozen=True)
class FaultEvent:
    simulation_time: float
    event_type: str
    details: str
    conditions: tuple[str, ...] = ()
    measurements: FailureMeasurements | None = None
    planned_duration_seconds: float | None = None
