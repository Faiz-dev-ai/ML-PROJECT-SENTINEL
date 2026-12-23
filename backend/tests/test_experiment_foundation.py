from dataclasses import FrozenInstanceError, replace
from random import Random
import json

import pytest
from pydantic import ValidationError

from backend.config import Settings
from backend.experiments.baseline_demo import observe, reference_machine, reference_scenarios
from backend.experiments.specification import DemandChange, ExperimentManifest, ExperimentSpec
from backend.experiments.trial import build_experiment_factory, open_trial
from backend.realtime.history import HistoryError
from backend.realtime.models import HistoryQuery
from backend.services.simulation import SimulationService
from simulation.faults.definitions import FaultKind, FaultParameters, FaultSpec
from simulation.faults.failure_rules import FailureRules, assess_deterministic
from simulation.faults.random_streams import FaultRandomStreams, derive_seed
from simulation.machines.machine import Lifecycle
from simulation.maintenance.maintenance import MaintenanceKind, MaintenancePlan
from simulation.models.state import MachineState

REVISION = "73ae54767b31ad58bbfb387cc5e4fbb50bca27cf"


def spec(**overrides):
    common = dict(scenario_id="foundation", source_revision=REVISION, seed=7, timestep_seconds=1,
                  horizon_seconds=12, machines=(reference_machine(),))
    return ExperimentSpec(**(common | overrides))


@pytest.mark.parametrize(("scenario", "causes", "time", "opportunity"), [
    ("normal", [], None, 2),
    ("hdf", ["HDF"], 1, None),
    ("pwf-startup", ["PWF"], 1, None),
    ("pwf-steady", [], None, 2),
    ("osf", ["OSF"], 2, None),
    ("twf", ["TWF"], 10, 2),
    ("rnf", ["RNF"], 4, 2),
])
def test_reference_failures_and_warning_opportunity(scenario, causes, time, opportunity):
    selected = next(s for s in reference_scenarios(REVISION) if s.scenario_id == scenario)
    with open_trial(selected) as trial:
        trace, observed = observe(trial)
        assert list(observed["causes"]) == causes
        assert observed["failure_s"] == time
        assert observed["first_eligible_sample_s"] == opportunity
        if scenario == "pwf-startup":
            event = next(event for event in trace[-1].events if event.event_type == "FAILURE")
            assert 0 < event.measurements.mechanical_power_w < 3500
        if scenario == "pwf-steady":
            assert trace[0].machine.latest.mechanical_power == pytest.approx(6283.1853)
        trial.reset()
        assert observe(trial)[0] == trace


def test_reference_rule_boundaries_and_independent_selection():
    nominal = dict(active=True, temperature_k=306.6, ambient_k=298, rpm=1380,
                   power_w=3500, torque_nm=40, wear_minutes=275, product_type="L")
    rules = FailureRules()
    assert assess_deterministic(rules, **nominal) == ()
    assert assess_deterministic(rules, **(nominal | {"power_w": 9000})) == ()
    severe = nominal | {"temperature_k": 305, "rpm": 1300, "power_w": 9000.001, "wear_minutes": 330}
    assert assess_deterministic(rules, **severe) == ("HDF", "PWF", "OSF")
    for kind in ("HDF", "PWF", "OSF"):
        assert assess_deterministic(replace(rules, enabled=frozenset({kind})), **severe) == (kind,)
    for product, wear in (("L", 275), ("M", 300), ("H", 325)):
        case = nominal | {"product_type": product, "wear_minutes": wear}
        assert assess_deterministic(rules, **case) == ()
        assert assess_deterministic(rules, **(case | {"wear_minutes": wear + .001})) == ("OSF",)
    assert rules.twf_min_minutes == 200 and rules.twf_max_minutes == 240
    assert rules.twf_failure_probability == 51 / 120 and rules.rnf_probability_per_cycle == .001


def test_progressive_faults_and_requested_demand_are_distinct():
    outcomes = {}
    for selected in reference_scenarios(REVISION):
        if selected.scenario_id not in {"normal", "overload", "tool", "rotational", "cooling", "demand-profile"}:
            continue
        with open_trial(selected) as trial:
            trace, _ = observe(trial)
            outcomes[selected.scenario_id] = trace[-1]
    normal = outcomes["normal"]
    overload = outcomes["overload"]
    assert overload.machine.requested_load == normal.machine.requested_load
    assert overload.machine.latest.torque > normal.machine.latest.torque
    assert outcomes["cooling"].machine.state.process_temperature > normal.machine.state.process_temperature
    assert outcomes["tool"].tool_degradation > 0
    assert outcomes["tool"].dataset_wear_minutes == normal.dataset_wear_minutes
    assert outcomes["rotational"].machine.state.actual_rpm < normal.machine.state.actual_rpm
    assert outcomes["rotational"].machine.commanded_rpm == normal.machine.commanded_rpm
    assert outcomes["demand-profile"].machine.requested_load == pytest.approx(.7)
    for kind in ("overload", "tool", "rotational", "cooling"):
        assert outcomes[kind].faults[0].severity == pytest.approx(.5)


def test_manifest_canonicalizes_orders_numbers_and_default_values():
    first = reference_machine(enabled_rules=("RNF", "HDF"), initial_dataset_wear=-0.0)
    second = reference_machine(machine_id="other")
    fault = FaultSpec("late", "bay", FaultKind.COOLING, .3, 6)
    other_fault = FaultSpec("early", "bay", FaultKind.TOOL, .3, 1)
    a = spec(machines=(first, second), faults=(fault, other_fault))
    b = spec(machines=(second, reference_machine(enabled_rules=("HDF", "RNF"))),
             faults=(other_fault, replace(fault, injection_time=6.0)))
    manifest = a.manifest()
    assert manifest.configuration_digest == b.manifest().configuration_digest
    assert manifest == ExperimentManifest.model_validate_json(manifest.model_dump_json())
    assert manifest.configuration_digest != spec(seed=8, machines=a.machines, faults=a.faults).manifest().configuration_digest
    with pytest.raises(ValidationError, match="frozen"):
        manifest.specification.machines[0].initial_load = .9
    with pytest.raises(FrozenInstanceError):
        manifest.specification.machines[0].physical.nominal_rpm = 1200
    tampered = manifest.model_dump(mode="json")
    tampered["specification"]["seed"] = 8
    with pytest.raises(ValidationError, match="digest"):
        ExperimentManifest.model_validate_json(json.dumps(tampered))


@pytest.mark.parametrize(("edit", "error"), [
    (lambda x: x.update(machines=x["machines"] * 2), "Duplicate machine"),
    (lambda x: x["machines"][0].update(start_running=False), "Offline initialization"),
    (lambda x: x["machines"][0].update(commanded_rpm=0), "positive commanded"),
    (lambda x: x["machines"][0].update(enabled_rules=["HDF", "HDF"]), "Duplicate failure rule"),
    (lambda x: x["machines"][0].update(enabled_rules=["unknown"]), "Input should be"),
    (lambda x: x["machines"][0]["physical"].update(osf_h=1), "Unexpected keyword"),
    (lambda x: x["machines"][0]["physical"].update(cooling_conductance=20000), "Unstable"),
    (lambda x: x.update(horizon_seconds=2.5), "integral number"),
    (lambda x: x.update(demand_profile=[dict(machine_id="bay", time_seconds=.25, load=.5)]), "timestep boundary"),
    (lambda x: x.update(demand_profile=[dict(machine_id="bay", time_seconds=1, load=.5)] * 2), "Conflicting demand"),
    (lambda x: x.update(faults=[dict(machine_id="unknown", fault_id="x", injection_time=1, kind="TOOL", severity=.5)]),
     "configured machine"),
    (lambda x: x.update(faults=[dict(machine_id="bay", fault_id="bad id", injection_time=1, kind="TOOL", severity=.5)]),
     "String should match pattern"),
    (lambda x: x.update(faults=[dict(machine_id="bay", fault_id="x", injection_time=1, kind="TOOL", severity=.5)] * 2),
     "Duplicate fault"),
    (lambda x: x["machines"][0].update(commanded_rpm=float("inf")), "finite"),
])
def test_manifest_rejects_invalid_scenarios(edit, error):
    data = json.loads(spec().canonical_json())
    edit(data)
    with pytest.raises(ValidationError, match=error):
        ExperimentSpec.model_validate_json(json.dumps(data))


def test_stream_seed_is_stable_and_mechanisms_are_independent():
    assert f'{derive_seed(7, "bay", "rnf_cycle"):064x}' == (
        "93f39f646beb72c5854ed8ea831d9764ee2e54a64ef806aa6f46180e96b5df3f"
    )
    left = FaultRandomStreams(7, "bay", "split-v1")
    right = FaultRandomStreams(7, "bay", "split-v1")
    for _ in range(25):
        left.initial_tool.random()
        left.replacement_tool.random()
        left.twf_decision.random()
    assert [left.rnf_cycle.random() for _ in range(10)] == [right.rnf_cycle.random() for _ in range(10)]
    assert right.rnf_cycle.random() != FaultRandomStreams(8, "bay", "split-v1").rnf_cycle.random()
    legacy = FaultRandomStreams(7, "bay", "legacy-v1")
    original = Random(7)
    assert legacy.initial_tool.uniform(200, 240) == original.uniform(200, 240)
    assert legacy.twf_decision.random() == original.random()
    assert legacy.rnf_cycle.random() == original.random()
    assert legacy.replacement_tool.uniform(200, 240) == original.uniform(200, 240)


def test_replacement_does_not_shift_rnf_exposure():
    machine = reference_machine(
        start_running=False, initial_state=MachineState(0, 310, 0), enabled_rules=("RNF",),
    )
    specification = spec(seed=62, machines=(machine,))
    reference = build_experiment_factory(specification)
    repaired = build_experiment_factory(specification)
    maintained = repaired.get_machine("bay")
    maintained.start_maintenance(MaintenancePlan(MaintenanceKind.REPLACE_TOOL, 1))
    repaired.step(1)
    reference.step(1)
    maintained.set_target_rpm(1500)
    maintained.start()
    reference.get_machine("bay").start()
    for manager in (reference, repaired):
        manager.step(4)
        record = manager.get_machine("bay").get_state()
        assert record.completed_cycles == 2
        assert record.failure_conditions == ("RNF",)
        assert record.events[-1].simulation_time == 5


def test_fresh_trials_replay_across_machine_order_and_keep_separate_histories():
    bay = reference_machine(enabled_rules=("RNF",))
    other = reference_machine(machine_id="other", enabled_rules=("RNF",))
    a = spec(seed=62, machines=(bay, other))
    b = spec(seed=62, machines=(other, bay))
    with open_trial(a) as left, open_trial(b) as right:
        assert left.generation != right.generation
        assert left.history.run_id != right.history.run_id
        for _ in range(4):
            left.advance()
        assert left.diagnostics("bay").failure_conditions == ("RNF",)
        assert right.diagnostics("bay").failure_conditions == ()
        for _ in range(4):
            right.advance()
        assert left.diagnostics("bay") == right.diagnostics("bay")
        assert left.diagnostics("other") == right.diagnostics("other")
        original = left.generation
        cursor = right.history.cursor()
        left.reset()
        assert left.history.records(HistoryQuery(generation=original))
        assert right.history.cursor() == cursor
        assert right.read().simulation_time == 4
        assert left.read().simulation_time == 0
    service = SimulationService(Settings(machine_count=1))
    try:
        machine = service.read().machines[0]
        assert machine.observation.lifecycle is Lifecycle.OFFLINE
        assert machine.observation.requested_load == .5
        assert machine.observation.state.actual_rpm == machine.dataset_wear_minutes == 0
    finally:
        service.close()


def test_demand_uses_control_semantics_and_skips_failed_machine():
    machine = reference_machine(enabled_rules=("HDF",), initial_state=MachineState(1300, 305, 0),
                                commanded_rpm=1300)
    change = DemandChange(machine_id="bay", time_seconds=0, load=.7)
    skip = DemandChange(machine_id="bay", time_seconds=2, load=.3)
    with open_trial(spec(machines=(machine,), horizon_seconds=3, demand_profile=(change, skip))) as trial:
        assert trial.advance().applied == (change,)
        trial.advance()
        last = trial.advance()
        assert last.skipped_lifecycle == (skip,)
        assert last.observations.machines[0].observation.requested_load == .7
        with pytest.raises(ValueError, match="horizon"):
            trial.advance()


def test_fractional_grid_and_cooling_bound_run_without_time_or_step_correction():
    base = reference_machine()
    physical = replace(base.physical, thermal_capacity=1, cooling_conductance=10)
    machine = reference_machine(physical=physical, fault_parameters=FaultParameters(assessment_interval_seconds=.07))
    with open_trial(spec(machines=(machine,), horizon_seconds=10, timestep_seconds=.1)) as trial:
        for _ in range(100):
            trial.advance()
        assert trial.read().simulation_time == pytest.approx(10)


def test_telemetry_stays_observable_and_out_of_range_values_are_not_clamped():
    machine = reference_machine(initial_state=MachineState(1100, 316, 0), commanded_rpm=1100)
    with open_trial(spec(machines=(machine,))) as trial:
        trial.advance()
        telemetry = trial.telemetry("bay")
        features = telemetry.payload.model_dump(mode="json")["features"]
        assert set(features) == {"air_temperature", "process_temperature", "rotational_speed",
                                 "torque", "tool_wear", "product_type"}
        assert features["rotational_speed"] == 1100
        assert features["process_temperature"] > 313.8
        assert len(telemetry.compatibility.warnings) == 2
        assert telemetry.inference.eligible


def test_failed_step_rolls_back_its_load_change_and_retries_the_same_tick(monkeypatch):
    change = DemandChange(machine_id="bay", time_seconds=0, load=.7)
    with open_trial(spec(demand_profile=(change,))) as trial:
        cursor = trial.history.cursor()
        original = trial.history.append

        def fail_samples(records):
            rows = list(records)
            if any(row.kind == "telemetry" and row.simulation_time > 0 for row in rows):
                raise HistoryError("test storage interruption")
            return original(rows)

        monkeypatch.setattr(trial.history, "append", fail_samples)
        with pytest.raises(HistoryError, match="interruption"):
            trial.advance()
        assert trial.read().simulation_time == 0
        assert trial.diagnostics("bay").machine.requested_load == .5
        assert trial.history.cursor() == cursor
        monkeypatch.setattr(trial.history, "append", original)
        assert trial.advance().applied == (change,)


def test_different_seed_changes_rnf_outcome_at_equal_cycle_exposure():
    machine = reference_machine(enabled_rules=("RNF",))
    with open_trial(spec(seed=7, machines=(machine,))) as reference, open_trial(spec(seed=62, machines=(machine,))) as other:
        for _ in range(4):
            reference.advance()
            other.advance()
        assert reference.diagnostics("bay").completed_cycles == other.diagnostics("bay").completed_cycles == 2
        assert reference.diagnostics("bay").failure_conditions == ()
        assert other.diagnostics("bay").failure_conditions == ("RNF",)
