import pytest

from simulation.engine.manager import SimulationManager
from simulation.machines.machine import Lifecycle, Machine
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import Environment, MachineState


def make_machine(identifier, conductance=25):
    config = MachineConfiguration(15, 50, 1500, 2, .1, 10000, conductance)
    return Machine(identifier, config, MachineState(0, 310, 0),
                   Environment(298), initial_load=.5)


def test_registration_steps_and_reset():
    manager = SimulationManager()
    a, b = make_machine("a"), make_machine("b")
    manager.register(a)
    manager.register(b)
    with pytest.raises(ValueError):
        manager.register(make_machine("a"))
    with pytest.raises(TypeError):
        manager.register(None)
    assert manager.get_machine("a") is a
    with pytest.raises(KeyError):
        manager.get_machine("absent")
    a.start()
    b.start()
    b.set_load(.9)
    snapshots = manager.step(10)
    assert manager.elapsed_seconds == 10
    assert snapshots["a"].latest.torque == 40
    assert snapshots["b"].latest.torque == 60
    assert snapshots["a"].state == a.get_state().state
    assert snapshots["a"].state != snapshots["b"].state
    assert manager.step(0) == manager.snapshots()
    manager.reset()
    assert manager.elapsed_seconds == 0
    assert all(s.lifecycle is Lifecycle.OFFLINE and s.latest is None
               for s in manager.snapshots().values())


def test_atomic_failure_after_first_preview():
    manager = SimulationManager()
    a, b = make_machine("a", 25), make_machine("b", 1000)
    manager.register(a)
    manager.register(b)
    a.start()
    b.start()
    before = manager.snapshots()
    with pytest.raises(ValueError):
        manager.step(20)  # a's ratio .05 valid; b's ratio 2 invalid
    assert manager.snapshots() == before
    assert manager.elapsed_seconds == 0
    with pytest.raises(ValueError):
        manager.step(float("nan"))
    assert manager.snapshots() == before


def test_deterministic_multi_machine_replay():
    manager = SimulationManager()
    for identifier in ("a", "b", "c"):
        m = make_machine(identifier)
        manager.register(m)
        m.start()
    for dt in (1, 2, 3):
        manager.step(dt)
    expected = manager.snapshots()
    manager.reset()
    for m in (manager.get_machine(i) for i in ("a", "b", "c")):
        m.start()
    for dt in (1, 2, 3):
        manager.step(dt)
    assert manager.snapshots() == expected


def test_manager_clock_overflow_preserves_machine():
    manager = SimulationManager()
    config = MachineConfiguration(0, 0, 1500, 2, 0, 10000, 0)
    machine = Machine("quiet", config, MachineState(0, 0, 0),
                      Environment(0))
    manager.register(machine)
    manager.step(1e308)
    before = manager.snapshots()
    with pytest.raises(ValueError):
        manager.step(1e308)
    assert manager.snapshots() == before
    assert manager.elapsed_seconds == 1e308


def test_manager_snapshot_history_and_zero_step():
    manager = SimulationManager()
    a, b = make_machine("a"), make_machine("b")
    manager.register(a)
    manager.register(b)
    a.start()
    old = manager.snapshots()
    assert manager.step(0) == old
    assert manager.elapsed_seconds == 0
    manager.step(1)
    assert old["a"].state.actual_rpm == 0
    assert old["b"].state.actual_rpm == 0
    assert manager.snapshots()["a"].state.actual_rpm > 0
    assert manager.snapshots()["b"].state.actual_rpm == 0
