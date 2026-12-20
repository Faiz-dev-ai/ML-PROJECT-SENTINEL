"""First-order response to a constant speed request."""
import math
from ._validation import nonnegative


def update_rotational_speed(rpm_current: float, rpm_target: float, delta_time: float, time_constant: float) -> float:
    """Return RPM after seconds; positive time constant (s) gives 63.2% response.

    Exact first-order relaxation, not an inertia/current/torque motor model.
    """
    for name, value in locals().copy().items():
        nonnegative(name, value)
    if time_constant == 0:
        raise ValueError("time_constant must be positive")
    weight = -math.expm1(-delta_time / time_constant)
    result = rpm_current * (1 - weight) + rpm_target * weight
    nonnegative("rpm", result)
    return result
