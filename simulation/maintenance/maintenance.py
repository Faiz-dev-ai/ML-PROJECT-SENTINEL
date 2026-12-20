"""Maintenance plans have finite positive simulation durations."""
from dataclasses import dataclass
from enum import Enum

from simulation.physics._validation import nonnegative


class MaintenanceKind(str, Enum):
    REPLACE_TOOL = "REPLACE_TOOL"
    REPAIR_COOLING = "REPAIR_COOLING"
    REPAIR_MECHANICAL = "REPAIR_MECHANICAL"
    GENERAL_RECOVERY = "GENERAL_RECOVERY"


@dataclass(frozen=True)
class MaintenancePlan:
    kind: MaintenanceKind
    duration_seconds: float

    def __post_init__(self) -> None:
        if not isinstance(self.kind, MaintenanceKind):
            raise TypeError("kind must be MaintenanceKind")
        nonnegative("duration_seconds", self.duration_seconds)
        if self.duration_seconds == 0:
            raise ValueError("maintenance duration must be positive")
