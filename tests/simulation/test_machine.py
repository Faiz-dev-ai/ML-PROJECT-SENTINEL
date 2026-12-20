from dataclasses import FrozenInstanceError, replace

import pytest

from simulation.machines.machine import Lifecycle, Machine
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import Environment, MachineState


CONFIG = MachineConfiguration(15, 50, 1500, 2, .1, 10000, 25)


def machine(name="m1", *, state=None, tolerance=1):
    return Machine(name, CONFIG, state or MachineState(0, 310, 0),
                   Environment(298), initial_load=.9,
                   stopping_tolerance_rpm=tolerance)


def test_initialization_and_isolated_snapshot():
    a, b = machine(), machine("m2")
    assert a.get_state().lifecycle is Lifecycle.OFFLINE
    assert a.get_state().state.actual_rpm == 0
    a.start()
    a.step(10)
    assert b.get_state().state.actual_rpm == 0
    with pytest.raises(FrozenInstanceError):
        a.get_state().state.actual_rpm = 123
    with pytest.raises(FrozenInstanceError):
        a.get_state().requested_load = 0
    assert a.get_state().state.tool_usage_minutes == pytest.approx(10/60)


def test_lifecycle_and_stopping():
    m = machine()
    with pytest.raises(ValueError):
        m.stop()
    m.start()
    with pytest.raises(ValueError):
        m.start()
    m.step(10)
    first = m.get_state()
    assert 0 < first.state.actual_rpm < 1500
    assert first.latest.torque == 60
    m.stop()
    assert m.get_state().lifecycle is Lifecycle.STOPPING
    assert m.get_state().commanded_rpm == 0
    with pytest.raises(ValueError):
        m.set_load(.5)
    with pytest.raises(ValueError):
        m.set_target_rpm(100)
    with pytest.raises(ValueError):
        m.start()
    m.step(10)
    assert 0 < m.get_state().state.actual_rpm < first.state.actual_rpm
    assert m.get_state().state.tool_usage_minutes == first.state.tool_usage_minutes
    m.step(10)
    stopped = m.get_state()
    assert stopped.lifecycle is Lifecycle.OFFLINE
    assert stopped.state.actual_rpm == 0
    assert stopped.latest.torque == 0
    assert stopped.latest.mechanical_power == 0
    assert stopped.latest.heat_generated == 0
    assert stopped.state.tool_usage_minutes == first.state.tool_usage_minutes
    with pytest.raises(ValueError):
        m.stop()
    m.step(10)
    assert m.get_state().state.process_temperature < stopped.state.process_temperature


def test_validation_and_no_partial_change():
    m = machine()
    before = m.get_state()
    for bad in (-1, float("nan"), float("inf"), None, True):
        with pytest.raises((ValueError, TypeError)):
            m.set_load(bad)
        with pytest.raises((ValueError, TypeError)):
            m.set_target_rpm(bad)
        with pytest.raises((ValueError, TypeError)):
            m.step(bad)
        assert m.get_state() == before
    with pytest.raises(ValueError):
        m.set_load(1.01)
    with pytest.raises(TypeError):
        m.set_environment(None)
    with pytest.raises(ValueError):
        Machine("", CONFIG, MachineState(0, 310, 0), Environment(298))
    with pytest.raises(ValueError):
        Machine("bad", CONFIG, MachineState(1, 310, 0), Environment(298))
    with pytest.raises(ValueError):
        machine(tolerance=0)


def test_zero_time_stability_and_reset():
    m = machine()
    m.start()
    first = m.get_state()
    assert m.step(0) == first
    with pytest.raises(ValueError):
        m.step(401)
    assert m.get_state() == first
    m.set_target_rpm(1000)
    m.set_load(.6)
    m.set_environment(Environment(300))
    moved = m.step(10)
    assert moved.latest.torque == 45
    assert moved.latest.mechanical_power > 0
    m.reset()
    restored = m.get_state()
    assert restored.lifecycle is Lifecycle.OFFLINE
    assert restored.state == MachineState(0, 310, 0)
    assert restored.requested_load == .9
    assert restored.commanded_rpm == 1500
    assert restored.environment == Environment(298)
    assert restored.latest is None


def test_reduced_load_and_determinism():
    a, b = machine(), machine("m2")
    for m in (a, b):
        m.start()
        m.step(10)
    a.set_load(.6)
    assert a.step(1).latest.mechanical_power < b.step(1).latest.mechanical_power
    assert a.get_state().state.process_temperature > 310
    first = a.get_state()
    a.reset()
    a.start()
    a.step(10)
    a.set_load(.6)
    assert a.step(1) == first


def test_configurable_stopping_tolerance():
    m = machine(tolerance=100)
    m.start()
    m.step(10)
    m.stop()
    before = m.get_state().state.tool_usage_minutes
    m.step(5)
    assert m.get_state().lifecycle is Lifecycle.STOPPING
    m.step(1)
    assert m.get_state().lifecycle is Lifecycle.OFFLINE
    assert m.get_state().state.actual_rpm == 0
    assert m.get_state().state.tool_usage_minutes == before


def test_offline_cooling_and_immediate_stop_before_first_step():
    m = machine()
    cooled = m.step(10)
    assert cooled.lifecycle is Lifecycle.OFFLINE
    assert cooled.state.process_temperature == pytest.approx(309.7)
    assert cooled.state.tool_usage_minutes == 0
    assert cooled.latest.torque == cooled.latest.mechanical_power == 0
    m.start()
    m.stop()
    m.step(10)
    assert m.get_state().lifecycle is Lifecycle.OFFLINE
    assert m.get_state().state.tool_usage_minutes == 0
    assert m.get_state().latest.mechanical_power == 0


def test_invalid_running_commands_and_snapshot_history():
    m = machine()
    m.start()
    m.step(1)
    old = m.get_state()
    for command in (lambda: m.set_target_rpm(0),
                    lambda: m.set_load(1.1),
                    lambda: m.set_target_rpm(float("nan"))):
        with pytest.raises(ValueError):
            command()
        assert m.get_state() == old
    m.set_load(.6)
    m.step(1)
    assert old.state != m.get_state().state
    assert old.latest.state == old.state
    m.reset()
    assert old.lifecycle is Lifecycle.RUNNING
    assert old.state.actual_rpm > 0


def test_zero_target_start_rejected_without_transition():
    m = machine()
    m.set_target_rpm(0)
    before = m.get_state()
    with pytest.raises(ValueError):
        m.start()
    assert m.get_state() == before
    m.set_target_rpm(100)
    m.start()
    assert m.get_state().lifecycle is Lifecycle.RUNNING
