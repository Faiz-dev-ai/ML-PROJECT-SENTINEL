"""Run F05 telemetry demo: .venv/bin/python -m simulation.examples.run_telemetry"""
from simulation.faults.definitions import ProcessParameters
from simulation.faults.fault_engine import FaultMachine
from simulation.faults.failure_rules import FailureRules
from simulation.faults.scenarios import build_demo_scenario
from simulation.maintenance.maintenance import MaintenanceKind, MaintenancePlan
from simulation.models.state import Environment, MachineState
from simulation.telemetry.noise import SensorNoiseConfig
from simulation.telemetry.service import TelemetryService


def show(label, sample):
    print(f"{label}: {sample.payload.to_json()}")
    print(f"  compatibility={sample.compatibility.status.value}; "
          f"warnings={sample.compatibility.warnings}; "
          f"eligible={sample.inference.eligible}; reason={sample.inference.reason}; "
          f"lifecycle={sample.operational.lifecycle}; "
          f"active_min={sample.operational.active_cutting_minutes:.3f}; "
          f"cycles={sample.operational.completed_process_cycles}")


def run_once(verbose: bool = True):
    manager, machine = build_demo_scenario()
    machine.start()
    service = TelemetryService()
    noisy = TelemetryService(noise=SensorNoiseConfig(air_temperature=.1,
                                                    process_temperature=.1,
                                                    rotational_speed=1.0,
                                                    torque=.1), seed=7)
    records = []
    for duration, label in ((2, "healthy"), (4, "fault affected"),
                            (4, "failed"), (20, "coasting")):
        manager.step(duration)
        sample = service.sample(machine, manager.elapsed_seconds)
        records.append(sample)
        if label == "healthy":
            noisy_sample = noisy.sample(machine, manager.elapsed_seconds)
            records.append(noisy_sample)
        if verbose:
            show(label, sample)
            if label == "healthy":
                show("seeded noisy", noisy_sample)
    machine.start_maintenance(MaintenancePlan(MaintenanceKind.REPLACE_TOOL, 2))
    manager.step(1)
    sample = service.sample(machine, manager.elapsed_seconds)
    records.append(sample)
    if verbose:
        show("maintenance", sample)

    # Separate machine demonstrates STOPPING without changing the fault scenario.
    stop = FaultMachine("stopping", machine.configuration,
                        MachineState(0, 310, 0), Environment(298),
                        product_type="M", process=ProcessParameters(2), initial_load=.5,
                        rules=FailureRules(enabled=frozenset()))
    stop.start()
    stop.step(2)
    stop.stop()
    stop.step(1)
    stop_sample = TelemetryService().sample(stop, 3)
    records.append(stop_sample)
    if verbose:
        show("stopping", stop_sample)
    return records


def main():
    first = run_once()
    assert first == run_once(False)
    print("deterministic replay: identical telemetry payloads and decisions")


if __name__ == "__main__":
    main()
