"""Validated, illustrative fault and process parameters."""
from dataclasses import dataclass, fields
from enum import Enum

from simulation.physics._validation import nonnegative


class FaultKind(str, Enum):
    COOLING = "COOLING"
    OVERLOAD = "OVERLOAD"
    ROTATIONAL = "ROTATIONAL"
    TOOL = "TOOL"


class FaultStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    REPAIRED = "REPAIRED"


@dataclass(frozen=True)
class FaultSpec:
    """Severity is [0,1]; progression_rate is severity/active second."""
    fault_id: str
    machine_id: str
    kind: FaultKind
    severity: float
    injection_time: float
    progression_rate: float = 0.0

    def __post_init__(self) -> None:
        for name in ("fault_id", "machine_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if not isinstance(self.kind, FaultKind):
            raise TypeError("kind must be FaultKind")
        for name in ("severity", "injection_time", "progression_rate"):
            nonnegative(name, getattr(self, name))
        if self.severity > 1:
            raise ValueError("severity must be <= 1")


@dataclass(frozen=True)
class FaultParameters:
    """Illustrative severity multipliers; all dimensionless except tool rate."""
    cooling_loss_fraction: float = 1.0
    overload_gain: float = 1.0
    speed_loss_fraction: float = 0.5
    response_slowdown: float = 1.0
    tool_degradation_rate: float = 0.01  # proxy units / active second / severity
    tool_torque_gain: float = 0.5  # torque multiplier per proxy unit
    warning_severity: float = 0.7
    physical_overheat_k: float | None = None  # optional independent safety limit
    assessment_interval_seconds: float = 1.0  # maximum integration/detection interval

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name == "physical_overheat_k" and value is None:
                continue
            nonnegative(field.name, value)
        for name in ("cooling_loss_fraction", "speed_loss_fraction", "warning_severity"):
            if getattr(self, name) > 1:
                raise ValueError(f"{name} must be <= 1")
        if self.assessment_interval_seconds == 0:
            raise ValueError("assessment_interval_seconds must be positive")


@dataclass(frozen=True)
class ProcessParameters:
    """Cycle duration in active seconds; dataset wear increment in minutes/cycle."""
    duration_seconds: float
    wear_l: float = 2.0
    wear_m: float = 3.0
    wear_h: float = 5.0

    def __post_init__(self) -> None:
        for field in fields(self):
            nonnegative(field.name, getattr(self, field.name))
        if self.duration_seconds == 0:
            raise ValueError("duration_seconds must be positive")

    def increment(self, product_type: str) -> float:
        return {"L": self.wear_l, "M": self.wear_m, "H": self.wear_h}[product_type]
