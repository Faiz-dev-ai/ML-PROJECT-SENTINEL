"""Non-negative mechanical magnitudes, not signed rotational dynamics."""
import math
from ._validation import nonnegative


def rpm_to_angular_velocity(rpm: float) -> float:
    """Convert non-negative revolutions/minute to radians/second."""
    nonnegative("rpm", rpm)
    result = rpm * (2 * math.pi / 60)
    nonnegative("angular velocity", result)
    return result


def calculate_torque(force: float, lever_arm: float) -> float:
    """Return torque (N m) for perpendicular force (N) and lever arm (m)."""
    nonnegative("force", force)
    nonnegative("lever_arm", lever_arm)
    result = force * lever_arm
    nonnegative("torque", result)
    return result


def calculate_mechanical_power(torque: float, rpm: float) -> float:
    """Return rotational mechanical power (W) from torque (N m) and RPM."""
    nonnegative("torque", torque)
    result = torque * rpm_to_angular_velocity(rpm)
    nonnegative("power", result)
    return result
