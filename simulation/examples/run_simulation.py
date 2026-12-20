"""Run three independent, illustrative machines.

Execute: .venv/bin/python -m simulation.examples.run_simulation
These are computed demonstration results, not calibrated predictions.
"""
from simulation.engine.manager import SimulationManager
from simulation.machines.machine import Machine
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import Environment, MachineState


def show(manager: SimulationManager, label: str) -> None:
    print(f"\n{label}: t={manager.elapsed_seconds:.1f} s")
    for identifier, snapshot in manager.snapshots().items():
        latest = snapshot.latest
        torque = latest.torque if latest else 0.0
        power = latest.mechanical_power if latest else 0.0
        print(f"{identifier}: {snapshot.lifecycle.value}, "
              f"rpm={snapshot.state.actual_rpm:.3f}, torque={torque:.3f} Nm, "
              f"power={power:.3f} W, T={snapshot.state.process_temperature:.3f} K, "
              f"active_usage={snapshot.state.tool_usage_minutes:.4f} min")


def main() -> None:
    config = MachineConfiguration(15, 50, 1500, 2, .1, 10000, 25)
    manager = SimulationManager()
    for identifier, temperature, load in (
        ("mill_A", 310, .5), ("drill_B", 306, .7), ("spindle_C", 312, .3)
    ):
        machine = Machine(identifier, config, MachineState(0, temperature, 0),
                          Environment(298), initial_load=load)
        manager.register(machine)
    show(manager, "Initialized")
    for identifier in ("mill_A", "drill_B", "spindle_C"):
        manager.get_machine(identifier).start()
    manager.step(10)
    show(manager, "Started and advanced")
    manager.get_machine("mill_A").set_load(.9)
    manager.get_machine("drill_B").set_load(.3)
    manager.step(10)
    show(manager, "Demand increased on A, reduced on B")
    manager.get_machine("spindle_C").stop()
    manager.step(10)
    show(manager, "C stopping")
    manager.reset()
    show(manager, "Reset")


if __name__ == "__main__":
    main()
