import pytest

from simulation.engine.manager import SimulationManager
from simulation.faults.definitions import FaultKind, FaultParameters, FaultSpec, FaultStatus, ProcessParameters
from simulation.faults.failure_rules import FailureRules, assess_deterministic
from simulation.faults.fault_engine import FaultMachine
from simulation.machines.machine import Lifecycle
from simulation.maintenance.maintenance import MaintenanceKind, MaintenancePlan
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import Environment, MachineState


C = MachineConfiguration(15, 50, 1500, 2, .1, 10000, 25)
NO_RULES = FailureRules(enabled=frozenset())


def make(identifier="m", *, product="L", duration=5, rules=NO_RULES, seed=4,
         state=None, config=C):
    return FaultMachine(identifier, config, state or MachineState(0, 310, 0),
                        Environment(298), product_type=product,
                        process=ProcessParameters(duration), rules=rules,
                        seed=seed, initial_load=.5)


@pytest.mark.parametrize("bad", [-1, 1.1, float("nan"), float("inf"), None, True])
def test_fault_severity_validation(bad):
    with pytest.raises((ValueError, TypeError)):
        FaultSpec("f", "m", FaultKind.COOLING, bad, 0)


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), None, True])
def test_fault_rate_validation(bad):
    with pytest.raises((ValueError, TypeError)):
        FaultSpec("f", "m", FaultKind.COOLING, .5, 0, bad)


def test_fault_schedule_and_validation():
    m = make()
    spec = FaultSpec("cool", "m", FaultKind.COOLING, .2, 2, .1)
    m.inject_fault(spec)
    before = m.get_state()
    with pytest.raises(ValueError):
        m.inject_fault(spec)
    with pytest.raises(ValueError):
        m.inject_fault(FaultSpec("wrong", "other", FaultKind.COOLING, .2, 2))
    assert m.get_state() == before
    m.start()
    m.step(2)
    fault = m.get_state().faults[0]
    assert fault.status is FaultStatus.ACTIVE
    assert fault.severity == .2
    m.step(2)
    assert m.get_state().faults[0].severity == pytest.approx(.4)
    with pytest.raises(ValueError):
        m.inject_fault(FaultSpec("past", "m", FaultKind.COOLING, .2, 1))


def test_cooling_overload_rotational_and_simultaneous_faults():
    healthy = make()
    damaged = make("d")
    healthy.start()
    damaged.start()
    damaged.inject_fault(FaultSpec("cool", "d", FaultKind.COOLING, .5, 0))
    damaged.inject_fault(FaultSpec("load", "d", FaultKind.OVERLOAD, .5, 0))
    damaged.inject_fault(FaultSpec("speed", "d", FaultKind.ROTATIONAL, .5, 0))
    healthy.step(2)
    damaged.step(2)
    assert damaged.get_state().machine.state.actual_rpm < healthy.get_state().machine.state.actual_rpm
    assert damaged.get_state().machine.latest.torque > healthy.get_state().machine.latest.torque
    assert damaged.get_state().machine.latest.heat_removed < healthy.get_state().machine.latest.heat_removed
    assert damaged.get_state().machine.configuration == C
    assert len([e for e in damaged.get_state().events if e.event_type == "FAULT_INJECTED"]) == 3
    assert healthy.get_state().faults == ()


def test_cooling_degradation_raises_temperature_without_sensor_override():
    healthy = make()
    damaged = make("d")
    healthy.start()
    damaged.start()
    damaged.inject_fault(FaultSpec("cool", "d", FaultKind.COOLING, .8, 0))
    healthy.step(10)
    damaged.step(10)
    assert damaged.get_state().machine.state.process_temperature > healthy.get_state().machine.state.process_temperature


def test_tool_proxy_and_wear_are_separate():
    m = make(duration=2)
    healthy = make("healthy", duration=2)
    m.inject_fault(FaultSpec("tool", "m", FaultKind.TOOL, .5, 0, .1))
    m.start()
    healthy.start()
    m.step(1)
    healthy.step(1)
    s = m.get_state()
    assert s.machine.state.tool_usage_minutes == pytest.approx(1/60)
    assert s.dataset_wear_minutes == 0
    assert s.completed_cycles == 0
    assert s.process_progress_seconds == 1
    assert s.tool_degradation > 0
    m.set_load(.1)
    healthy.set_load(.1)
    m.step(1)
    healthy.step(1)
    assert m.get_state().dataset_wear_minutes == 2
    assert m.get_state().tool_degradation >= s.tool_degradation
    assert m.get_state().machine.latest.torque > healthy.get_state().machine.latest.torque


@pytest.mark.parametrize("product,increment", [("L",2),("M",3),("H",5)])
def test_process_cycles_and_partial_stop(product, increment):
    m = make(product=product, duration=2)
    m.start()
    m.step(5)
    s = m.get_state()
    assert s.completed_cycles == 2
    assert s.dataset_wear_minutes == 2 * increment
    assert s.process_progress_seconds == pytest.approx(1)
    assert s.machine.state.tool_usage_minutes == pytest.approx(5/60)
    m.stop()
    assert m.get_state().process_progress_seconds == 0
    m.step(10)
    assert m.get_state().dataset_wear_minutes == 2 * increment
    assert m.get_state().machine.state.tool_usage_minutes == pytest.approx(5/60)


def test_failure_rule_boundaries_and_offline_exclusion():
    r = FailureRules()
    args = dict(active=True, temperature_k=306.6, ambient_k=298,
                rpm=1379, power_w=3500, torque_nm=40, wear_minutes=0,
                product_type="L")
    assert assess_deterministic(r, **args) == ()
    assert assess_deterministic(r, **{**args,"temperature_k":306.5}) == ("HDF",)
    assert assess_deterministic(r, **{**args,"power_w":3499}) == ("PWF",)
    assert assess_deterministic(r, **{**args,"power_w":9001}) == ("PWF",)
    assert assess_deterministic(r, **{**args,"wear_minutes":275}) == ()
    assert assess_deterministic(r, **{**args,"wear_minutes":275.01}) == ("OSF",)
    assert assess_deterministic(r, **{**args,"active":False,"rpm":0,"power_w":0}) == ()
    assert assess_deterministic(r, **{**args,"temperature_k":306.5,"rpm":1300,"power_w":3499,"wear_minutes":300}) == ("HDF","PWF","OSF")


@pytest.mark.parametrize("product,limit", [("L",11000),("M",12000),("H",13000)])
def test_product_specific_osf_strict_boundary(product, limit):
    rules = FailureRules(enabled=frozenset({"OSF"}))
    values = dict(active=True, temperature_k=310, ambient_k=298,
                  rpm=1500, power_w=6000, torque_nm=50,
                  wear_minutes=limit / 50, product_type=product)
    assert assess_deterministic(rules, **values) == ()
    assert assess_deterministic(
        rules, **{**values, "wear_minutes": limit / 50 + .01}
    ) == ("OSF",)


def test_seeded_twf_failure_and_targeted_replacement():
    rules = FailureRules(enabled=frozenset({"TWF"}), twf_min_minutes=2,
                         twf_max_minutes=2, twf_failure_probability=1)
    m = make(duration=1, rules=rules)
    m.start()
    m.step(1)
    s = m.get_state()
    assert s.failure_conditions == ("TWF",)
    assert s.machine.lifecycle is Lifecycle.FAILED
    assert s.machine.latest.mechanical_power == 0
    assert s.machine.latest.torque == 0
    assert s.completed_cycles == 1
    history = s.machine.state.tool_usage_minutes
    m.step(20)
    assert m.get_state().machine.state.actual_rpm == 0
    with pytest.raises(ValueError):
        m.start()
    m.start_maintenance(MaintenancePlan(MaintenanceKind.REPLACE_TOOL, 3))
    m.step(2)
    assert m.get_state().machine.lifecycle is Lifecycle.MAINTENANCE
    m.step(1)
    restored = m.get_state()
    assert restored.machine.lifecycle is Lifecycle.OFFLINE
    assert restored.dataset_wear_minutes == 0
    assert restored.machine.state.tool_usage_minutes == history
    assert restored.machine.state.process_temperature != 310
    assert restored.failure_conditions == ()
    assert sum(e.event_type == "FAILURE" for e in restored.events) == 1
    assert any(e.event_type == "RECOVERED" for e in restored.events)


def test_twf_replacement_due_without_failure():
    r = FailureRules(enabled=frozenset({"TWF"}), twf_min_minutes=2,
                     twf_max_minutes=2, twf_failure_probability=0)
    m = make(duration=1, rules=r)
    m.start()
    m.step(1)
    assert m.get_state().machine.lifecycle is Lifecycle.STOPPING
    assert m.get_state().tool_replacement_due
    assert m.get_state().failure_conditions == ()
    m.step(20)
    with pytest.raises(ValueError):
        m.start()
    m.start_maintenance(MaintenancePlan(MaintenanceKind.REPLACE_TOOL, 1))
    m.step(1)
    assert not m.get_state().tool_replacement_due
    m.set_target_rpm(1500)
    m.start()


def test_rnf_is_per_completed_cycle_and_failure_event_is_unique():
    r = FailureRules(enabled=frozenset({"RNF"}), rnf_probability_per_cycle=1)
    m = make(duration=2, rules=r)
    m.start()
    m.step(1)
    assert m.get_state().failure_conditions == ()
    m.step(1)
    assert m.get_state().failure_conditions == ("RNF",)
    m.step(10)
    assert sum(e.event_type == "FAILURE" for e in m.get_state().events) == 1
    assert m.get_state().completed_cycles == 1
    assert m.get_state().machine.latest.mechanical_power == 0
    assert m.get_state().machine.state.tool_usage_minutes == pytest.approx(2/60)
    assert m.get_state().machine.state.process_temperature < 310.1


def test_targeted_repair_and_resume_block():
    m = make()
    m.inject_fault(FaultSpec("cool", "m", FaultKind.COOLING, .5, 0))
    m.inject_fault(FaultSpec("mechanical", "m", FaultKind.OVERLOAD, .5, 0))
    m.start()
    m.step(1)
    m.stop()
    m.step(20)
    m.start_maintenance(MaintenancePlan(MaintenanceKind.REPAIR_COOLING, 2))
    with pytest.raises(ValueError):
        m.start()
    m.step(2)
    status = {f.spec.fault_id:f.status for f in m.get_state().faults}
    assert status == {"cool":FaultStatus.REPAIRED,"mechanical":FaultStatus.ACTIVE}
    with pytest.raises(ValueError):
        m.start()
    m.start_maintenance(MaintenancePlan(MaintenanceKind.REPAIR_MECHANICAL, 2))
    m.step(2)
    m.set_target_rpm(1500)
    m.start()
    assert m.get_state().machine.lifecycle is Lifecycle.RUNNING
    assert sum(e.event_type == "RECOVERED" for e in m.get_state().events) == 1


def test_reset_and_deterministic_replay():
    m = make(duration=2, rules=FailureRules(enabled=frozenset({"RNF"}), rnf_probability_per_cycle=.5))
    m.inject_fault(FaultSpec("tool", "m", FaultKind.TOOL, .3, 1, .1))
    m.start()
    m.step(5)
    first = m.get_state()
    m.reset()
    assert m.get_state().completed_cycles == 0
    assert m.get_state().dataset_wear_minutes == 0
    assert m.get_state().faults[0].status is FaultStatus.SCHEDULED
    m.start()
    m.step(5)
    assert m.get_state() == first


def test_atomic_manager_random_rollback():
    r = FailureRules(enabled=frozenset({"RNF"}), rnf_probability_per_cycle=.5)
    a, control = make("a",duration=1,rules=r), make("a",duration=1,rules=r)
    bad_config = MachineConfiguration(15,50,1500,2,.1,10000,1000)
    bad = make("bad",config=bad_config,duration=1)
    manager = SimulationManager()
    manager.register(a)
    manager.register(bad)
    a.start()
    bad.start()
    before = manager.snapshots()
    with pytest.raises(ValueError):
        manager.step(20)
    assert manager.snapshots() == before
    assert manager.elapsed_seconds == 0
    control.start()
    a.step(2)
    control.step(2)
    assert a.get_state() == control.get_state()


def test_rule_and_maintenance_validation():
    for bad in (-1,0,float("nan"),float("inf")):
        with pytest.raises(ValueError):
            ProcessParameters(bad)
    with pytest.raises(ValueError):
        FailureRules(rnf_probability_per_cycle=1.1)
    with pytest.raises(ValueError):
        FaultParameters(cooling_loss_fraction=1.1)
    with pytest.raises(ValueError):
        MaintenancePlan(MaintenanceKind.REPLACE_TOOL,0)
    with pytest.raises(ValueError):
        make(product="X")


def test_physical_overheat_is_distinct_from_ai4i_hdf():
    m = FaultMachine(
        "hot", C, MachineState(0, 310, 0), Environment(310),
        product_type="L", process=ProcessParameters(5),
        parameters=FaultParameters(physical_overheat_k=309),
        rules=FailureRules(enabled=frozenset({"HDF"})),
    )
    m.step(1)  # OFFLINE: no AI4I machining rule is eligible
    assert m.get_state().failure_conditions == ("PHYSICAL_OVERHEAT",)
    assert m.get_state().machine.lifecycle is Lifecycle.FAILED
    assert m.get_state().completed_cycles == 0


def test_warning_is_separate_from_failure():
    m = make()
    m.inject_fault(FaultSpec("cool", "m", FaultKind.COOLING, .8, 0))
    m.start()
    m.step(1)
    assert m.get_state().warnings == ("cool",)
    assert m.get_state().failure_conditions == ()
    assert m.get_state().machine.lifecycle is Lifecycle.RUNNING
    assert m.get_observation() == m.get_state().machine
    assert not hasattr(m.get_observation(), "faults")


def test_offline_does_not_trigger_machining_failure_rules():
    m = make(rules=FailureRules(), state=MachineState(0, 300, 0))
    m.step(10)
    assert m.get_state().machine.lifecycle is Lifecycle.OFFLINE
    assert m.get_state().failure_conditions == ()
    assert m.get_state().completed_cycles == 0


def test_zero_time_keeps_fault_schedule_cycles_and_randomness():
    rules = FailureRules(enabled=frozenset({"RNF"}), rnf_probability_per_cycle=.5)
    a, b = make("m", duration=1, rules=rules), make("m", duration=1, rules=rules)
    for machine in (a, b):
        machine.inject_fault(FaultSpec("cool", "m", FaultKind.COOLING, .5, 0))
        machine.start()
    before = a.get_state()
    a.step(0)
    assert a.get_state() == before
    assert a.get_state().faults[0].status is FaultStatus.SCHEDULED
    a.step(1)
    b.step(1)
    assert a.get_state() == b.get_state()


def test_general_recovery_does_not_repair_active_fault():
    r = FailureRules(enabled=frozenset({"RNF"}), rnf_probability_per_cycle=1)
    m = make(duration=1, rules=r)
    m.inject_fault(FaultSpec("cool", "m", FaultKind.COOLING, .5, 0))
    m.start()
    m.step(1)
    assert m.get_state().machine.lifecycle is Lifecycle.FAILED
    m.step(20)
    m.start_maintenance(MaintenancePlan(MaintenanceKind.GENERAL_RECOVERY, 2))
    m.step(2)
    assert m.get_state().faults[0].status is FaultStatus.ACTIVE
    assert not any(e.event_type == "RECOVERED" for e in m.get_state().events)
    with pytest.raises(ValueError):
        m.start()


def test_demo_scenario_replays_identically():
    from simulation.examples.run_fault_simulation import run_once

    assert run_once(False) == run_once(False)


def test_failure_event_preserves_pre_shutdown_measurements():
    r = FailureRules(enabled=frozenset({"PWF"}))
    m = make(duration=5, rules=r)
    m.start()
    m.step(2)
    s = m.get_state()
    events = [e for e in s.events if e.event_type == "FAILURE"]
    assert len(events) == 1
    event = events[0]
    assert event.simulation_time == 1
    assert event.conditions == ("PWF",)
    assert 0 < event.measurements.mechanical_power_w < r.pwf_min_w
    assert event.measurements.rpm > 0
    assert event.measurements.torque_nm == 40
    assert event.measurements.process_temperature_k > 0
    assert event.measurements.ambient_temperature_k == 298
    assert event.measurements.dataset_wear_minutes == 0
    assert s.machine.latest.mechanical_power == 0
    assert not hasattr(m.get_observation(), "failure_conditions")


def test_large_and_small_steps_detect_same_startup_failure():
    rules = FailureRules(enabled=frozenset({"PWF"}))
    large, small = make(duration=5, rules=rules), make(duration=5, rules=rules)
    large.start()
    small.start()
    large.step(2)
    small.step(1)
    small.step(1)
    assert large.get_state() == small.get_state()
    assert large.get_state().failure_conditions == ("PWF",)


def test_cycle_and_scheduled_fault_boundaries_match_step_partition():
    a, b = make(duration=2), make(duration=2)
    for machine in (a, b):
        machine.inject_fault(FaultSpec("cool", "m", FaultKind.COOLING, .5, .5))
        machine.start()
    a.step(5)
    for dt in (.5, 1.5, 3):
        b.step(dt)
    assert a.get_state() == b.get_state()
    assert a.get_state().completed_cycles == 2
    assert a.get_state().process_progress_seconds == pytest.approx(1)


def test_failed_manager_preview_rolls_back_maintenance_and_events():
    manager = SimulationManager()
    maintained = make("maintained")
    bad_config = MachineConfiguration(15, 50, 1500, 2, .1, 10000, 10000)
    bad = make("bad", config=bad_config)
    manager.register(maintained)
    manager.register(bad)
    maintained.start_maintenance(MaintenancePlan(MaintenanceKind.GENERAL_RECOVERY, 2))
    before = manager.snapshots()
    with pytest.raises(ValueError):
        manager.step(2)
    assert manager.snapshots() == before
    assert maintained.get_state().maintenance_remaining_seconds == 2
    assert manager.elapsed_seconds == 0


def test_assessment_interval_validation_and_simultaneous_conditions():
    with pytest.raises(ValueError):
        FaultParameters(assessment_interval_seconds=0)
    r = FailureRules(enabled=frozenset({"PWF"}))
    m = FaultMachine(
        "m", C, MachineState(0, 310, 0), Environment(298),
        product_type="L", process=ProcessParameters(5), rules=r,
        parameters=FaultParameters(physical_overheat_k=309),
        initial_load=.5,
    )
    m.start()
    m.step(1)
    failure = next(e for e in m.get_state().events if e.event_type == "FAILURE")
    assert failure.conditions == ("PWF", "PHYSICAL_OVERHEAT")
    assert len([e for e in m.get_state().events if e.event_type == "FAILURE"]) == 1
