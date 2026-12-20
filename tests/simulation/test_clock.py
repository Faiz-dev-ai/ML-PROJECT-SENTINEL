import pytest
from simulation.engine.clock import SimulationClock


def test_clock_advance_reset_and_validation():
    clock = SimulationClock()
    assert clock.elapsed_seconds == 0
    assert clock.advance(1.5) == 1.5
    assert clock.advance(0) == 1.5
    for bad in (-1, float("nan"), float("inf"), -float("inf"), None, True):
        with pytest.raises((ValueError, TypeError)):
            clock.advance(bad)
        assert clock.elapsed_seconds == 1.5
    clock.reset()
    assert clock.elapsed_seconds == 0


def test_clock_overflow_is_atomic():
    clock = SimulationClock()
    clock.advance(1e308)
    with pytest.raises(ValueError):
        clock.advance(1e308)
    assert clock.elapsed_seconds == 1e308
