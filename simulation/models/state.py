"""Separate mathematical state, operating request and environment."""
from dataclasses import dataclass, fields
from simulation.physics._validation import nonnegative


@dataclass(frozen=True)
class MachineState:
    """Actual RPM, absolute temperature (K), active tool usage (minutes)."""
    actual_rpm: float
    process_temperature: float
    tool_usage_minutes: float

    def __post_init__(self) -> None:
        for field in fields(self):
            nonnegative(field.name, getattr(self, field.name))


@dataclass(frozen=True)
class OperatingInputs:
    """Requested RPM, demand [0,1], and explicit cutting engagement."""
    commanded_rpm: float
    load: float
    cutting: bool

    def __post_init__(self) -> None:
        nonnegative("commanded_rpm", self.commanded_rpm)
        nonnegative("load", self.load)
        if self.load > 1:
            raise ValueError("load must be at most 1")
        if not isinstance(self.cutting, bool):
            raise TypeError("cutting must be bool")


@dataclass(frozen=True)
class Environment:
    """Ambient absolute temperature in Kelvin."""
    ambient_temperature: float

    def __post_init__(self) -> None:
        nonnegative("ambient_temperature", self.ambient_temperature)
