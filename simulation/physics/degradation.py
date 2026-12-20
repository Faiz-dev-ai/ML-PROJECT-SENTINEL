"""Usage bookkeeping is a proxy, not a physical wear measurement."""
from ._validation import nonnegative


def accumulate_usage(current_usage: float, accumulation_rate: float, delta_time: float) -> float:
    """Return usage units + (usage units/time unit) * time units.

    Caller must use consistent time units (for example seconds throughout).
    Non-negative rates preserve accumulated usage: lower demand never repairs
    wear. No machine-specific wear law or failure threshold is implied.
    """
    nonnegative("current_usage", current_usage)
    nonnegative("accumulation_rate", accumulation_rate)
    nonnegative("delta_time", delta_time)
    result = current_usage + accumulation_rate * delta_time
    nonnegative("new usage", result)
    return result
