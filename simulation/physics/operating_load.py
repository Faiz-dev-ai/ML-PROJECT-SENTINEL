"""Illustrative running torque; no calibrated cutting-force law."""
from ._validation import nonnegative


def calculate_running_torque(baseline_torque: float, torque_coefficient: float, load: float) -> float:
    """Return N m from non-negative N m coefficients and normalized load [0,1]."""
    for name, value in locals().copy().items():
        nonnegative(name, value)
    if load > 1:
        raise ValueError("load must be at most 1")
    result = baseline_torque + torque_coefficient * load
    nonnegative("torque", result)
    return result
