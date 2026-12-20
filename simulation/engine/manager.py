"""Atomic common-step coordination of independent machines."""
from simulation.engine.clock import SimulationClock
from simulation.machines.machine import Machine, MachineSnapshot
from simulation.physics._validation import nonnegative


class SimulationManager:
    """Register machines and advance all on one deterministic clock."""

    def __init__(self) -> None:
        self._machines: dict[str, Machine] = {}
        self._clock = SimulationClock()

    @property
    def elapsed_seconds(self) -> float:
        return self._clock.elapsed_seconds

    def register(self, machine: Machine) -> None:
        """Add a machine with a unique identifier; reject invalid objects."""
        if not isinstance(machine, Machine):
            raise TypeError("machine must be Machine")
        if machine.machine_id in self._machines:
            raise ValueError(f"duplicate machine_id: {machine.machine_id}")
        self._machines[machine.machine_id] = machine

    def get_machine(self, machine_id: str) -> Machine:
        """Return registered controllable machine or raise KeyError."""
        return self._machines[machine_id]

    def snapshots(self) -> dict[str, MachineSnapshot]:
        """Return independent immutable views keyed by machine identifier."""
        return {key: machine.get_state() for key, machine in self._machines.items()}

    def step(self, delta_time: float) -> dict[str, MachineSnapshot]:
        """Preview every calculation before any state or clock commits."""
        nonnegative("delta_time", delta_time)
        next_time = self._clock._preview(delta_time)
        candidates = {key: machine._preview(delta_time)
                      for key, machine in self._machines.items()}
        for key, candidate in candidates.items():
            self._machines[key]._commit(candidate)
        self._clock._seconds = next_time
        return self.snapshots()

    def reset(self) -> None:
        """Reset all registered machines and the simulation clock."""
        for machine in self._machines.values():
            machine.reset()
        self._clock.reset()
