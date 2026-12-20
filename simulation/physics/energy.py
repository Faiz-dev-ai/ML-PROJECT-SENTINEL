"""Effective contribution to a single thermal node."""
from ._validation import nonnegative


def calculate_heat_generation(mechanical_power: float, heat_fraction: float) -> float:
    """Return W from shaft W times fraction [0,1]; not measured motor efficiency."""
    nonnegative("mechanical_power", mechanical_power)
    nonnegative("heat_fraction", heat_fraction)
    if heat_fraction > 1:
        raise ValueError("heat_fraction must be at most 1")
    return mechanical_power * heat_fraction
