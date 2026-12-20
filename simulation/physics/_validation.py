"""Shared scalar validation for mathematical functions."""
import math


def nonnegative(name: str, value: float) -> None:
    """Require a finite, non-negative real scalar; reject booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a real number")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and non-negative")


def finite(name: str, value: float) -> None:
    """Require a finite real scalar, allowing either sign."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a real number")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
