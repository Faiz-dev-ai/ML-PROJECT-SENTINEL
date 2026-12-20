"""Lumped thermal equations; coefficients are supplied by the caller."""
from ._validation import finite, nonnegative


def calculate_heat_transfer(
    cooling_coefficient: float, process_temperature: float,
    ambient_temperature: float,
) -> float:
    """Return outward heat flow (W), using conductance (W/K) and Kelvin.

    Negative flow means heat enters from the surroundings. Temperatures
    may be zero Kelvin but must not be negative.
    """
    nonnegative("cooling_coefficient", cooling_coefficient)
    nonnegative("process_temperature", process_temperature)
    nonnegative("ambient_temperature", ambient_temperature)
    result = cooling_coefficient * (process_temperature - ambient_temperature)
    finite("heat transfer", result)
    return result


def update_temperature(
    temperature: float, heat_generated: float, heat_removed: float,
    thermal_capacity: float, delta_time: float,
) -> float:
    """Return Kelvin after an explicit Euler thermal step.

    Heat rates are W, capacity is J/K, elapsed time is seconds.
    Generation is non-negative; signed outward removal allows ambient heating.
    Stability depends on time step and model parameters; no automatic clamping.
    """
    nonnegative("temperature", temperature)
    nonnegative("heat_generated", heat_generated)
    finite("heat_removed", heat_removed)
    nonnegative("thermal_capacity", thermal_capacity)
    if thermal_capacity == 0:
        raise ValueError("thermal_capacity must be positive")
    nonnegative("delta_time", delta_time)
    if delta_time == 0:
        return temperature
    result = temperature + ((heat_generated - heat_removed) / thermal_capacity) * delta_time
    nonnegative("updated temperature", result)
    return result
