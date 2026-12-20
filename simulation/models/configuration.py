"""Machine-independent parameter bundle; no calibrated defaults."""
from dataclasses import dataclass, fields
from simulation.physics._validation import nonnegative


@dataclass(frozen=True)
class MachineConfiguration:
    """Torque parameters: N m; nominal speed: RPM; response: s; heat fraction: 1.

    Capacity: J/K; cooling conductance: W/K. Nominal speed is a reference,
    not a maximum. All parameters must be supplied explicitly.
    """
    baseline_torque: float
    torque_coefficient: float
    nominal_rpm: float
    speed_time_constant: float
    heat_fraction: float
    thermal_capacity: float
    cooling_conductance: float

    def __post_init__(self) -> None:
        for field in fields(self):
            nonnegative(field.name, getattr(self, field.name))
        for name in ("nominal_rpm", "speed_time_constant", "thermal_capacity"):
            if getattr(self, name) == 0:
                raise ValueError(f"{name} must be positive")
        if self.heat_fraction > 1:
            raise ValueError("heat_fraction must be at most 1")
