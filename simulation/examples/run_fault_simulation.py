"""Execute a seeded, illustrative F04 scenario without ML or sensor fabrication.

Run: .venv/bin/python -m simulation.examples.run_fault_simulation
"""
from simulation.faults.scenarios import build_demo_scenario
from simulation.maintenance.maintenance import MaintenanceKind, MaintenancePlan


def show(manager, label):
    print(f"\n{label}: t={manager.elapsed_seconds:.1f}s")
    for identifier, snapshot in manager.snapshots().items():
        if identifier == "affected":
            ground = snapshot
            s = ground.machine
            wear = ground.dataset_wear_minutes
            degradation = ground.tool_degradation
            cycles = ground.completed_cycles
            conditions = ",".join(ground.failure_conditions) or "-"
            faults = ",".join(
                f"{f.spec.fault_id}:{f.severity:.2f}/{f.status.value}"
                for f in ground.faults
            ) or "-"
        else:
            s = snapshot
            wear, degradation, cycles, conditions, faults = 0.0, 0.0, 0, "-", "-"
        latest = s.latest
        print(
            f"{identifier}: {s.lifecycle.value}, RPM={s.state.actual_rpm:.2f}, "
            f"torque={latest.torque if latest else 0:.2f} Nm, "
            f"power={latest.mechanical_power if latest else 0:.2f} W, "
            f"T={s.state.process_temperature:.3f} K, "
            f"active={s.state.tool_usage_minutes:.3f} min, "
            f"wear={wear:.1f} min, degradation={degradation:.4f}, cycles={cycles}, "
            f"conditions={conditions}, faults={faults}"
        )


def run_once(verbose=True):
    manager, affected = build_demo_scenario()
    affected.start()
    manager.get_machine("reference").start()
    if verbose:
        show(manager, "Initial")
    for duration, label in (
        (2, "Healthy process"),
        (2, "Cooling degradation"),
        (2, "Overload and tool degradation"),
        (4, "Progression and failure"),
        (20, "Failed spindle coasts and cools"),
    ):
        manager.step(duration)
        if verbose:
            show(manager, label)
    for kind, label in (
        (MaintenanceKind.REPLACE_TOOL, "Tool replaced"),
        (MaintenanceKind.REPAIR_COOLING, "Cooling repaired"),
        (MaintenanceKind.REPAIR_MECHANICAL, "Mechanical fault repaired"),
    ):
        affected.start_maintenance(MaintenancePlan(kind, 2))
        manager.step(2)
        if verbose:
            show(manager, label)
    affected.set_target_rpm(1500)
    affected.start()
    manager.step(2)
    if verbose:
        show(manager, "Recovered operation")
        print("\nAffected machine events:")
        for event in affected.get_state().events:
            measurement = (
                f" [pre-shutdown RPM={event.measurements.rpm:.2f}, "
                f"torque={event.measurements.torque_nm:.2f} Nm, "
                f"power={event.measurements.mechanical_power_w:.2f} W, "
                f"T={event.measurements.process_temperature_k:.3f} K, "
                f"wear={event.measurements.dataset_wear_minutes:.1f} min]"
                if event.measurements else ""
            )
            print(
                f"  t={event.simulation_time:.1f}s {event.event_type}: "
                f"{event.details}{measurement}"
            )
    return manager.snapshots()


def main():
    first = run_once()
    second = run_once(False)
    assert first == second, "scenario replay differed"
    print("\nDeterministic replay: identical snapshots and events")


if __name__ == "__main__":
    main()
