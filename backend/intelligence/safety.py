"""Local execution gates. The external controller chooses the command."""
from backend.config import IntelligenceSettings
from backend.schemas import ControlsRequest
from backend.services.simulation import SimulationService
from simulation.machines.machine import Lifecycle
from simulation.telemetry.compatibility import CompatibilityStatus
from .schemas import AdjustSpeed, AppliedState, Command, Continue, ControlledShutdown, ReduceLoad, Warn


def rejection_reason(command: Command, sample, machine, settings: IntelligenceSettings) -> str | None:
    timestamp = sample.payload.simulation_time
    if not command.issued_at <= timestamp <= command.expires_at:
        return "command_outside_validity_window"
    if machine.lifecycle is not Lifecycle.RUNNING or machine.state.actual_rpm <= 0 or machine.requested_load <= 0:
        return "lifecycle_conflict"
    if isinstance(command, (Warn, Continue)):
        return None
    if not isinstance(command, (ReduceLoad, AdjustSpeed, ControlledShutdown)):
        return "requires_manual_stopped_machine_workflow"
    if sample.compatibility.status is not CompatibilityStatus.WITHIN_OBSERVED_RANGES:
        return "dataset_compatibility_warning"
    if isinstance(command, ReduceLoad):
        target = command.parameters.target_load
        if not (settings.min_load <= target < machine.requested_load
                and settings.min_rpm <= machine.commanded_rpm <= settings.max_rpm):
            return "outside_control_envelope"
    if isinstance(command, AdjustSpeed):
        target = command.parameters.target_rpm
        if not (settings.min_rpm <= target <= settings.max_rpm
                and target < machine.commanded_rpm and machine.requested_load >= settings.min_load):
            return "outside_control_envelope"
    return None


def execute_command(service: SimulationService, machine_id: str, command: Command):
    """Dispatch only operations with a verified public simulator implementation."""
    if isinstance(command, ReduceLoad):
        result = service.execute("controls", machine_id, ControlsRequest(load=command.parameters.target_load))
    elif isinstance(command, AdjustSpeed):
        result = service.execute("controls", machine_id, ControlsRequest(rpm=command.parameters.target_rpm))
    elif isinstance(command, ControlledShutdown):
        result = service.execute("stop", machine_id)
    elif isinstance(command, Warn):
        return "recorded", "warning_recorded", None
    elif isinstance(command, Continue):
        return "recorded", "no_change_requested", None
    else:
        raise ValueError("Unsupported intervention")
    state = result.observation
    return "executed", "simulator_command_committed", AppliedState(
        lifecycle=state.lifecycle.value, requested_load=state.requested_load,
        commanded_rpm=state.commanded_rpm,
    )
