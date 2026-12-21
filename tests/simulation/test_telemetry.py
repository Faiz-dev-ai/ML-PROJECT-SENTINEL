"""F05 telemetry boundary, scheduler and replay tests."""
import json

import pytest
from pydantic import ValidationError

from simulation.faults.scenarios import build_demo_scenario
from simulation.faults.fault_engine import FaultMachine
from simulation.faults.definitions import ProcessParameters
from simulation.maintenance.maintenance import MaintenanceKind, MaintenancePlan
from simulation.telemetry.compatibility import CompatibilityStatus, assess_compatibility
from simulation.telemetry.noise import SensorNoiseConfig
from simulation.telemetry.schemas import TelemetryFeatures, TelemetryMessage
from simulation.telemetry.service import TelemetryService


def setup_scenario():
    manager, affected = build_demo_scenario()
    affected.start()
    manager.get_machine("reference").start()
    return manager, affected


def test_schema_round_trip_and_exact_fields():
    message = TelemetryMessage.model_validate({
        "schema_version": "1.0.0", "machine_id": "m", "simulation_time": 120.5,
        "features": {"air_temperature": 298, "process_temperature": 310,
                     "rotational_speed": 1500, "torque": 40, "tool_wear": 100,
                     "product_type": "M"},
    })
    raw = message.to_json()
    assert TelemetryMessage.model_validate_json(raw) == message
    assert type(json.loads(raw)["features"]["tool_wear"]) is float
    assert set(json.loads(raw)) == {"schema_version", "machine_id", "simulation_time", "features"}


@pytest.mark.parametrize("bad", [True, "298", float("nan"), float("inf"), -1, 10**1000])
def test_invalid_measurement_rejected(bad):
    with pytest.raises(ValidationError):
        TelemetryFeatures(air_temperature=bad, process_temperature=310,
                          rotational_speed=1500, torque=40, tool_wear=2,
                          product_type="L")


def test_missing_extra_version_and_product_rejected():
    valid = dict(air_temperature=298, process_temperature=310,
                 rotational_speed=1500, torque=40, tool_wear=2, product_type="L")
    for change in (dict(product_type="X"), dict(hidden_fault="cool")):
        with pytest.raises(ValidationError):
            TelemetryFeatures.model_validate(valid | change)
    valid.pop("torque")
    with pytest.raises(ValidationError):
        TelemetryFeatures.model_validate(valid)
    with pytest.raises(ValidationError):
        TelemetryMessage(schema_version="2.0.0", machine_id="m",
                         simulation_time=0, features=TelemetryFeatures(
                             air_temperature=298, process_temperature=310,
                             rotational_speed=1500, torque=40, tool_wear=0,
                             product_type="L"))


def test_wear_mapping_and_hidden_truth_exclusion():
    manager, machine = setup_scenario()
    manager.step(2)
    sample = TelemetryService().sample(machine, manager.elapsed_seconds)
    assert sample.payload.features.tool_wear == 2
    assert sample.operational.active_cutting_minutes == pytest.approx(2 / 60)
    assert sample.operational.completed_process_cycles == 1
    observation = machine.get_observation()
    assert json.loads(sample.payload.to_json())["features"] == {
        "air_temperature": observation.environment.ambient_temperature,
        "process_temperature": observation.state.process_temperature,
        "rotational_speed": observation.state.actual_rpm,
        "torque": observation.latest.torque,
        "tool_wear": 2.0,
        "product_type": "L",
    }
    serialized = sample.payload.to_json()
    for hidden in ("faults", "severity", "failure_conditions", "events",
                   "tool_degradation", "maintenance", "rng", "completed_cycles"):
        assert hidden not in serialized
    assert machine.get_state().faults  # ground truth remains separately available


def test_zero_noise_and_seeded_replay_without_state_mutation():
    manager, machine = setup_scenario()
    manager.step(2)
    before = machine.get_state()
    plain = TelemetryService().sample(machine, 2)
    assert plain.payload.features.rotational_speed == before.machine.state.actual_rpm
    config = SensorNoiseConfig(.1, .2, 2, .3)
    first = TelemetryService(noise=config, seed=42).sample(machine, 2)
    second = TelemetryService(noise=config, seed=42).sample(machine, 2)
    assert first == second
    assert machine.get_state() == before
    assert first.payload.features.tool_wear == plain.payload.features.tool_wear


def test_independent_machine_and_sensor_streams():
    manager, machine = setup_scenario()
    config = SensorNoiseConfig(air_temperature=.2)
    service_a = TelemetryService(noise=config, seed=3)
    first_a = service_a.sample(machine, 0).payload
    other_machine = FaultMachine("another", machine.configuration,
                                 machine.get_observation().state,
                                 machine.get_observation().environment,
                                 product_type="L", process=ProcessParameters(2))
    service_a.sample(other_machine, 0)
    service_b = TelemetryService(noise=config, seed=3)
    assert service_b.sample(machine, 0).payload == first_a
    manager.step(1)
    second_a = service_a.sample(machine, 1).payload
    assert service_b.sample(machine, 1).payload == second_a


def test_one_sensor_noise_does_not_advance_another():
    manager, machine = setup_scenario()
    both = TelemetryService(noise=SensorNoiseConfig(air_temperature=.2,
                                                    process_temperature=.3), seed=3)
    air_only = TelemetryService(noise=SensorNoiseConfig(air_temperature=.2), seed=3)
    for time in (0, 1, 2):
        if time:
            manager.step(1)
        assert (both.sample(machine, time).payload.features.air_temperature ==
                air_only.sample(machine, time).payload.features.air_temperature)


def test_invalid_noise_does_not_advance_rng_or_schedule():
    manager, machine = setup_scenario()
    config = SensorNoiseConfig(air_temperature=.2, torque=.3)
    service = TelemetryService(noise=config, seed=3)
    with pytest.raises(ValidationError):
        service.sample(machine, 0)
    with pytest.raises(ValidationError):
        service.sample(machine, 0)
    assert service._last_sample == {}
    assert service.sensors._streams == {}
    manager.step(1)
    assert service.sample(machine, 1) == TelemetryService(noise=config, seed=3).sample(machine, 1)


def test_compatibility_invalid_outside_and_within():
    base = dict(air_temperature=298, process_temperature=310,
                rotational_speed=1500, torque=40, tool_wear=2, product_type="L")
    assert assess_compatibility(base).status is CompatibilityStatus.WITHIN_OBSERVED_RANGES
    outside = assess_compatibility(base | {"rotational_speed": 3000})
    assert outside.status is CompatibilityStatus.OUTSIDE_OBSERVED_RANGE
    assert "rotational_speed" in outside.warnings[0]
    assert assess_compatibility(base | {"torque": -1}).status is CompatibilityStatus.PHYSICALLY_INVALID


def test_sampling_cadence_large_steps_zero_time_and_reset():
    manager, machine = setup_scenario()
    service = TelemetryService()
    assert service.sample(machine, 0) is not None
    assert service.sample(machine, 0) is None
    manager.step(.5)
    assert service.sample(machine, .5) is None
    manager.step(2)
    assert service.sample(machine, 2.5).payload.simulation_time == 2.5
    assert service.sample(machine, 2.5) is None
    assert service.sample(machine, 2.9) is None
    service.reset()
    manager.reset()
    assert service.sample(machine, 0) is not None


def test_eligibility_lifecycle_and_range_warning():
    manager, machine = setup_scenario()
    service = TelemetryService()
    initial = service.sample(machine, 0)
    assert not initial.inference.eligible  # zero RPM despite RUNNING
    manager.step(2)
    running = service.sample(machine, 2)
    assert running.inference.eligible
    assert running.compatibility.status is CompatibilityStatus.OUTSIDE_OBSERVED_RANGE
    assert running.inference.warnings == running.compatibility.warnings
    assert running.payload.features.rotational_speed == machine.get_observation().state.actual_rpm
    machine.stop()
    manager.step(1)
    assert not service.sample(machine, 3).inference.eligible


def test_failure_maintenance_and_deterministic_replay():
    def run():
        manager, machine = setup_scenario()
        service = TelemetryService(noise=SensorNoiseConfig(air_temperature=.1), seed=5)
        samples = []
        for duration in (2, 2, 2, 4, 20):
            manager.step(duration)
            samples.append(service.sample(machine, manager.elapsed_seconds))
        assert not samples[-2].inference.eligible  # failure
        assert samples[-2].operational.lifecycle == "FAILED"
        machine.start_maintenance(MaintenancePlan(MaintenanceKind.REPLACE_TOOL, 2))
        manager.step(1)
        maintenance = service.sample(machine, manager.elapsed_seconds)
        assert not maintenance.inference.eligible
        assert maintenance.operational.lifecycle == "MAINTENANCE"
        return samples, maintenance
    assert run() == run()


def test_invalid_sampling_configuration():
    for value in (0, -1, float("nan"), float("inf"), True):
        with pytest.raises((TypeError, ValueError)):
            TelemetryService(interval_seconds=value)
    with pytest.raises(ValueError):
        SensorNoiseConfig(torque=-.1)


def test_strict_header_and_nested_instance_validation():
    _, machine = setup_scenario()
    message = TelemetryService().sample(machine, 0).payload
    data = message.model_dump()
    for change in ({"machine_id": b"affected"}, {"simulation_time": "0"},
                   {"simulation_time": float("inf")}, {"failure_conditions": []}):
        with pytest.raises(ValidationError):
            TelemetryMessage.model_validate(data | change)
    invalid = message.features.model_copy(update={"torque": float("nan")})
    with pytest.raises(ValidationError):
        TelemetryMessage.model_validate(data | {"features": invalid})
    assert assess_compatibility(invalid).status is CompatibilityStatus.PHYSICALLY_INVALID


def test_fractional_boundary_emits_only_once():
    manager, machine = setup_scenario()
    service = TelemetryService(interval_seconds=.1)
    assert service.sample(machine, 0) is not None
    manager.step(.3)
    assert service.sample(machine, manager.elapsed_seconds).payload.simulation_time == .3
    assert service.sample(machine, manager.elapsed_seconds) is None
    manager.step(.05)
    assert service.sample(machine, manager.elapsed_seconds) is None
    manager.step(.05)
    assert service.sample(machine, manager.elapsed_seconds) is not None


def test_large_step_cannot_relabel_endpoint_and_rejection_preserves_sample():
    manager, machine = setup_scenario()
    config = SensorNoiseConfig(air_temperature=.2)
    service = TelemetryService(noise=config, seed=4)
    manager.step(5)
    with pytest.raises(ValueError, match="observation time"):
        service.sample(machine, 1)
    expected = TelemetryService(noise=config, seed=4).sample(machine, 5)
    assert service.sample(machine, 5) == expected
    assert service.sample(machine, 5) is None


def test_reset_replays_seeded_samples_on_same_service():
    manager, machine = setup_scenario()
    service = TelemetryService(noise=SensorNoiseConfig(air_temperature=.2))

    def sample_run():
        samples = [service.sample(machine, 0)]
        for _ in range(3):
            manager.step(1)
            samples.append(service.sample(machine, manager.elapsed_seconds))
        return samples

    first = sample_run()
    manager.reset()
    with pytest.raises(ValueError, match="time reversed"):
        service.sample(machine, 0)
    service.reset()
    machine.start()
    assert sample_run() == first


def test_offline_and_spinning_without_load_are_ineligible():
    manager, machine = build_demo_scenario()
    service = TelemetryService()
    offline = service.sample(machine, 0)
    assert offline.operational.lifecycle == "OFFLINE"
    assert not offline.inference.eligible
    machine.set_load(0)
    machine.start()
    manager.step(2)
    idle = service.sample(machine, 2)
    assert idle.payload.features.rotational_speed > 0
    assert not idle.inference.eligible
    assert idle.inference.reason == "running but not actively cutting"
