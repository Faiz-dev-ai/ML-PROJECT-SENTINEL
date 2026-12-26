"""Internal execution seam for isolated verification and eventual F07-B integration."""
import json
from collections.abc import Callable

from backend.services.simulation import InferenceSnapshot, ServiceError, SimulationService
from .receipts import ExecutionReceipt
from .safety import execute_command, rejection_reason
from .schemas import Command, ControlledShutdown, Correlation, ReduceLoad, Warn


class DurableExecution:
    def __init__(self, simulation: SimulationService):
        if simulation.history is None or not simulation.history.persistent:
            raise ValueError("Durable execution requires a persistent simulator history store")
        self._simulation = simulation
        self._ledger = simulation.history.receipts

    def open_session(self, generation):
        with self._simulation.integration_guard(generation):
            return self._ledger.open_session(generation)

    def retire_session(self, session_id):
        with self._simulation.integration_guard():
            self._ledger.retire(session_id)

    def process(self, snapshot: InferenceSnapshot, correlation: Correlation, command: Command,
                *, permit: Callable[[], bool]) -> ExecutionReceipt:
        """Handle a validated proposal. The caller supplies mode, prediction and deadline authorization."""
        simulation = self._simulation
        context = snapshot.context
        session = context.controller_session_id
        machine = correlation.machine_id
        if (session is None or (machine, correlation.generation, correlation.state_revision,
                                correlation.sample_id, correlation.simulation_time) !=
                (context.machine_id, context.generation, context.state_revision,
                 context.sample_id, context.simulation_time)):
            raise ServiceError(409, "correlation_mismatch", "Command does not match the operational snapshot")
        intent = json.dumps({"correlation": correlation.model_dump(mode="json"),
                             "command": command.model_dump(mode="json")},
                            sort_keys=True, separators=(",", ":"), allow_nan=False)
        settings = simulation.settings.intelligence
        mechanical = isinstance(command, (ReduceLoad, ControlledShutdown))
        with simulation.integration_guard(correlation.generation):
            self._ledger.require_active(session, correlation.generation)
            existing = self._ledger.replay(session, correlation, command, intent)
            if existing is not None:
                return existing
            current = simulation.is_current(snapshot)
            receipt_id = self._ledger.reserve(session, correlation, command, intent,
                                              mechanical=mechanical, limit=settings.command_limit)
            with simulation.recording_transaction():
                applied = None
                outcome, reason = "rejected", "autonomous_disabled"
                observation = simulation.read(machine).observation
                if not current:
                    reason = "stale_telemetry"
                elif mechanical and self._ledger.last_acknowledged(session, machine) != context.last_acked_receipt_id:
                    reason = "receipt_context_changed"
                elif settings.allow_autonomous and permit():
                    if correlation.simulation_time > command.expires_at:
                        outcome, reason = "expired", "command_expired"
                    elif not isinstance(command, (Warn, ReduceLoad, ControlledShutdown)):
                        reason = "unsupported_controller_command"
                    else:
                        reason = rejection_reason(command, snapshot.sample, observation, settings)
                        if reason is None:
                            try:
                                outcome, reason, _ = execute_command(simulation, machine, command)
                            except ServiceError as error:
                                outcome, reason = "failed", error.code
                elif settings.allow_autonomous:
                    reason = "execution_not_permitted"
                generation, revision, timestamp, state = simulation.receipt_observation(machine)
                if outcome == "executed":
                    applied = state
                receipt = ExecutionReceipt(
                    receipt_id=receipt_id, controller_session_id=session, correlation=correlation,
                    command_id=command.command_id, outcome=outcome, reason=reason,
                    result_generation=generation, result_revision=revision, applied_state=applied,
                    applied_at_simulation_time=timestamp if applied is not None else None,
                )
                self._ledger.resolve(receipt)
                return receipt
