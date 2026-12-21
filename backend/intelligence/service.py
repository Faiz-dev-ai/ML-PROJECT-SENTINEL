"""Explicit inference cycles with generation, revision and mode checks."""
from collections import deque
import logging
from time import monotonic
from uuid import uuid4

from pydantic import ValidationError

from backend.config import IntelligenceSettings
from backend.services.simulation import ServiceError, SimulationService
from .client import IntelligenceClient, IntelligenceError
from .safety import execute_command, rejection_reason
from .schemas import (
    Correlation, InferenceRequest, IntegrationStatus, InterventionRecord, Mode,
    Prediction, PredictionRecord,
)


class IntegrationService:
    def __init__(
        self, simulation: SimulationService, settings: IntelligenceSettings,
        client: IntelligenceClient | None,
    ):
        self._simulation = simulation
        self._settings = settings
        self._client = client
        self._mode: Mode = "monitoring_only"
        self._mode_revision = 0
        self._availability = "untested" if client else "unconfigured"
        self._last_error = None
        self._predictions = deque(maxlen=settings.history_limit)
        self._interventions = deque(maxlen=settings.history_limit)
        self._ledger_generation = simulation.generation
        self._processed: set[tuple[str, str]] = set()

    def _status(self):
        return IntegrationStatus(
            availability=self._availability, mode=self._mode,
            autonomous_permitted=self._settings.allow_autonomous,
            provenance=self._client.provenance if self._client else None,
            last_error=self._last_error,
        )

    def status(self):
        with self._simulation.integration_guard():
            return self._status()

    def set_mode(self, mode: Mode):
        with self._simulation.integration_guard():
            if mode == "autonomous" and not self._settings.allow_autonomous:
                raise ServiceError(403, "autonomous_disabled", "Autonomous execution is disabled by server configuration")
            if mode != self._mode:
                self._mode = mode
                self._mode_revision += 1
            return self._status()

    def predictions(self, machine_id: str):
        with self._simulation.integration_guard():
            self._simulation.read(machine_id)
            return [record for record in reversed(self._predictions)
                    if record.prediction.correlation.machine_id == machine_id]

    def latest(self, machine_id: str):
        with self._simulation.integration_guard():
            return next((record for record in self.predictions(machine_id)
                         if record.prediction.correlation.generation == self._simulation.generation
                         and record.disposition != "stale_response"), None)

    def interventions(self, machine_id: str):
        with self._simulation.integration_guard():
            self._simulation.read(machine_id)
            return [record for record in reversed(self._interventions)
                    if record.correlation.machine_id == machine_id]

    def infer(self, machine_id: str) -> PredictionRecord:
        with self._simulation.integration_guard():
            if self._client is None:
                self._simulation.read(machine_id)
                raise ServiceError(503, "service_unconfigured", "Intelligence service is not configured")
            snapshot = self._simulation.inference_snapshot(machine_id)
            mode_revision = self._mode_revision
            started = monotonic()
            request = InferenceRequest(
                correlation=Correlation(
                    request_id=uuid4().hex, machine_id=machine_id, sample_id=snapshot.sample_id,
                    simulation_time=snapshot.sample.payload.simulation_time,
                    generation=snapshot.generation, state_revision=snapshot.revision,
                ),
                telemetry=snapshot.sample.payload,
            )

        try:
            prediction = Prediction.model_validate(self._client.predict(request))
            if prediction.correlation != request.correlation:
                raise IntelligenceError(502, "correlation_mismatch", "Prediction does not match the telemetry request")
        except (IntelligenceError, ValidationError) as error:
            if isinstance(error, ValidationError):
                error = IntelligenceError(502, "invalid_response", "Prediction response failed validation")
            with self._simulation.integration_guard():
                self._availability, self._last_error = "degraded", error.code
            raise ServiceError(error.status, error.code, error.message) from None

        with self._simulation.integration_guard():
            self._availability, self._last_error = "available", None
            current = self._simulation.is_current(snapshot)
            fresh = current and monotonic() - started <= self._settings.max_response_age
            disposition = "accepted"
            if not fresh:
                disposition = "stale_response"
            elif not prediction.prediction_valid:
                disposition = "invalid_prediction"

            intervention = None
            if prediction.intervention is not None:
                intervention = self._intervention(prediction, snapshot, disposition, mode_revision)

            record = PredictionRecord(
                prediction=prediction, provenance=self._client.provenance,
                compatibility_warnings=snapshot.sample.compatibility.warnings,
                disposition=disposition, intervention=intervention,
            )
            self._predictions.append(record)
            return record

    def _intervention(self, prediction: Prediction, snapshot, disposition, mode_revision):
        command = prediction.intervention
        assert command is not None
        correlation = prediction.correlation
        key = (correlation.machine_id, command.command_id)
        generation = self._simulation.generation
        if self._ledger_generation != generation:
            self._processed.clear()
            self._ledger_generation = generation
        reason = None
        authorized = False
        applied_state = None
        outcome = "rejected"
        if correlation.generation == generation and key in self._processed:
            reason = "duplicate_command"
        elif disposition == "stale_response":
            reason = disposition
        elif len(self._processed) >= self._settings.command_limit:
            reason = "command_ledger_full"
        else:
            # Retain command IDs independently of the rolling diagnostic history.
            self._processed.add(key)
            if disposition != "accepted":
                reason = disposition
            elif mode_revision != self._mode_revision:
                reason = "mode_changed"
            elif self._mode != "autonomous":
                reason = "monitoring_only"
            else:
                machine = self._simulation.read(correlation.machine_id).observation
                reason = rejection_reason(command, snapshot.sample, machine, self._settings)
                if reason is None:
                    authorized = True
                    try:
                        outcome, reason, applied_state = execute_command(
                            self._simulation, correlation.machine_id, command
                        )
                    except ServiceError as error:
                        outcome, reason = "failed", error.code
                    except Exception:
                        logging.getLogger(__name__).exception("Intervention execution failed")
                        outcome, reason = "failed", "internal_error"

        record = InterventionRecord(
            correlation=correlation, model_version=prediction.model_version,
            provenance=self._client.provenance, command=command,
            authorized=authorized, outcome=outcome, reason=reason,
            applied_state=applied_state,
        )
        self._interventions.append(record)
        return record

    def close(self):
        if self._client is not None:
            self._client.close()
