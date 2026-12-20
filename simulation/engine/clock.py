"""Simulation time is independent of wall-clock time."""
from simulation.physics._validation import nonnegative


class SimulationClock:
    """Elapsed simulation seconds, initially zero."""

    def __init__(self) -> None:
        self._seconds = 0.0

    @property
    def elapsed_seconds(self) -> float:
        return self._seconds

    def _preview(self, delta_time: float) -> float:
        nonnegative("delta_time", delta_time)
        next_time = self._seconds + delta_time
        nonnegative("elapsed_seconds", next_time)
        return next_time

    def advance(self, delta_time: float) -> float:
        """Validate and advance by non-negative finite seconds."""
        self._seconds = self._preview(delta_time)
        return self._seconds

    def reset(self) -> None:
        """Return simulation time to zero."""
        self._seconds = 0.0
