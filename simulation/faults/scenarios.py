"""Illustrative reproducible scenario construction; not calibrated AI4I."""
from simulation.engine.manager import SimulationManager
from simulation.faults.definitions import FaultKind, FaultSpec, ProcessParameters
from simulation.faults.failure_rules import FailureRules
from simulation.faults.fault_engine import FaultMachine
from simulation.machines.machine import Machine
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import Environment, MachineState


def build_demo_scenario() -> tuple[SimulationManager, FaultMachine]:
    """Schedule cooling, overload and tool degradation with seed 7."""
    config = MachineConfiguration(15, 50, 1500, 2, .1, 10000, 25)
    manager = SimulationManager()
    affected = FaultMachine(
        "affected", config, MachineState(0, 310, 0), Environment(298),
        product_type="L", process=ProcessParameters(2),
        rules=FailureRules(enabled=frozenset({"OSF"}), osf_l=500),
        seed=7, initial_load=.5,
    )
    reference = Machine(
        "reference", config, MachineState(0, 310, 0), Environment(298),
        initial_load=.5,
    )
    affected.inject_fault(FaultSpec("cool", "affected", FaultKind.COOLING, .6, 2))
    affected.inject_fault(FaultSpec("overload", "affected", FaultKind.OVERLOAD, .5, 4))
    affected.inject_fault(FaultSpec("tool", "affected", FaultKind.TOOL, .5, 4, .05))
    manager.register(affected)
    manager.register(reference)
    return manager, affected
