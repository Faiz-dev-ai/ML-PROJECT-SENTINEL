"""Serialized transactions over private in-memory simulation state."""
from copy import deepcopy
from contextlib import contextmanager
from dataclasses import dataclass
from threading import RLock
from uuid import uuid4
from backend.schemas import MachineView, SimulationView, TelemetryView
from backend.realtime.history import HistoryStore, Record
from backend.intelligence.receipts import OperationalContext, ReceiptState
from backend.realtime.receipt_ledger import ReceiptConflict
from simulation.engine.manager import SimulationManager
from simulation.faults.fault_engine import FaultMachine
from simulation.faults.definitions import ProcessParameters, FaultKind, FaultSpec
from simulation.faults.failure_rules import FailureRules
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import MachineState, Environment
from simulation.maintenance.maintenance import MaintenanceKind, MaintenancePlan
from simulation.telemetry.service import TelemetrySample, TelemetryService


INTERNAL_COMMAND = object()


@dataclass(frozen=True)
class InferenceSnapshot:
    generation: str
    revision: int
    sample_id: str
    sample: TelemetrySample
    context: OperationalContext


class ServiceError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def build_factory(settings):
    manager = SimulationManager()
    for index in range(settings.machine_count):
        manager.register(FaultMachine(
            f"machine_{index + 1:03d}", MachineConfiguration(15, 50, 1500, 2, .1, 10000, 25),
            MachineState(0, 310, 0), Environment(298), product_type="M",
            process=ProcessParameters(2), initial_load=.5, seed=index,
            rules=FailureRules(enabled=frozenset({"OSF"})),
        ))
    return manager


class SimulationService:
    def __init__(self, settings, history: HistoryStore | None = None, *, manager_factory=None):
        self.settings = settings
        self._lock = RLock()
        self._manager = build_factory(settings) if manager_factory is None else manager_factory()
        self._telemetry = TelemetryService(settings.sample_interval)
        self._cache = {}
        self._sample(self._manager, self._telemetry, self._cache)
        self.generation = uuid4().hex
        self._revision = 0
        self._sample_revision = 0
        self._closed = False
        self.history = history
        if history is not None:
            with history.transaction():
                history.add_generation(self.generation, "startup")
                history.append(self._telemetry_records(self.generation, self._cache))

    @staticmethod
    def _telemetry_records(generation, cache):
        for machine_id, sample in cache.items():
            timestamp = sample.payload.simulation_time
            yield Record(generation, machine_id, "telemetry", timestamp.hex(), timestamp, {
                "telemetry": sample.payload.model_dump(mode="json"),
                "operational": sample.operational.model_dump(mode="json"),
            })

    def _event_records(self, generation, manager, operation, identifier, request):
        visible = {"FAILURE", "FAILURE_CONDITION", "FAULT_INJECTED", "MAINTENANCE_STARTED",
                   "MAINTENANCE_COMPLETED", "RECOVERED", "TOOL_REPLACEMENT_DUE"}
        for machine_id, snapshot in manager.snapshots().items():
            offset = 0 if operation == "reset" else len(self._manager.get_machine(machine_id).get_state().events)
            for index, event in enumerate(snapshot.events[offset:], offset):
                if event.event_type in visible:
                    payload = {"type": event.event_type}
                    if event.event_type.startswith("MAINTENANCE_"):
                        payload["maintenance_kind"] = event.details
                    yield Record(generation, machine_id, "event", f"event:{index}", event.simulation_time, payload)
        if operation == "faults":
            yield Record(generation, identifier, "event", f"scheduled:{request.fault_id}", manager.elapsed_seconds,
                         {"type": "FAULT_SCHEDULED", "injection_time": request.injection_time})

    @contextmanager
    def recording_transaction(self):
        """Commit an F07 outcome and any simulator change in one SQLite transaction."""
        with self.integration_guard():
            if self.history is None:
                yield
                return
            checkpoint = (self._manager, self._telemetry, self._cache, self.generation,
                          self._revision, self._sample_revision)
            try:
                with self.history.transaction():
                    yield
            except BaseException:
                (self._manager, self._telemetry, self._cache, self.generation,
                 self._revision, self._sample_revision) = checkpoint
                raise

    def fault_snapshot(self, identifier):
        """Internal plant diagnostics for experiment instrumentation."""
        with self.integration_guard():
            return self._machine(self._manager, identifier).get_state()

    def observable_flags(self, identifier):
        with self.integration_guard():
            snapshot = self._machine(self._manager, identifier).get_state()
            return (any(fault.status.value == "ACTIVE" for fault in snapshot.faults),
                    snapshot.maintenance is not None)

    @contextmanager
    def integration_guard(self, generation=INTERNAL_COMMAND):
        """Serialize integration decisions with simulator commands."""
        with self._lock:
            self._ensure_open()
            if generation is None and not self.settings.allow_legacy_unguarded_commands:
                raise ServiceError(428, "generation_required", "Supply the current X-Simulation-Generation header")
            if generation is not INTERNAL_COMMAND and generation is not None and generation != self.generation:
                raise ServiceError(412, "stale_generation", "The simulation was reset or restarted. Review the current state before submitting again.")
            yield

    def inference_snapshot(self, identifier: str, *, controller_session_id: str | None = None) -> InferenceSnapshot:
        with self.integration_guard():
            self._machine(self._manager, identifier)
            sample = self._cache[identifier]
            timestamp = sample.payload.simulation_time
            if self._sample_revision != self._revision or timestamp != self._manager.elapsed_seconds:
                raise ServiceError(409, "stale_telemetry", "Advance to a new telemetry sample")
            if not sample.inference.eligible:
                raise ServiceError(409, "ineligible_machine", "Machine is not eligible for inference")
            acknowledged = None
            if controller_session_id is not None:
                if self.history is None:
                    raise ServiceError(503, "history_required", "Controller sessions require history storage")
                try:
                    self.history.receipts.require_active(controller_session_id, self.generation)
                except ReceiptConflict as error:
                    raise ServiceError(409, str(error), "Controller session is no longer active") from error
                acknowledged = self.history.receipts.last_acknowledged(controller_session_id, identifier)
            operational = sample.operational
            sample_id = f"{self.generation}:{identifier}:{timestamp.hex()}"
            context = OperationalContext(
                machine_id=identifier, generation=self.generation, state_revision=self._revision,
                simulation_time=timestamp, sample_id=sample_id, requested_load=operational.requested_load,
                commanded_rpm=operational.commanded_rpm, lifecycle=operational.lifecycle,
                controller_session_id=controller_session_id, last_acked_receipt_id=acknowledged,
            )
            return InferenceSnapshot(self.generation, self._revision, sample_id, sample, context)

    def receipt_observation(self, identifier):
        """Read the authoritative command result, including measured and commanded RPM."""
        with self.integration_guard():
            machine = self._machine(self._manager, identifier).get_observation()
            state = ReceiptState(lifecycle=machine.lifecycle.value, requested_load=machine.requested_load,
                                 commanded_rpm=machine.commanded_rpm, actual_rpm=machine.state.actual_rpm)
            return self.generation, self._revision, self._manager.elapsed_seconds, state

    def is_current(self, snapshot: InferenceSnapshot) -> bool:
        with self.integration_guard():
            return (snapshot.generation == self.generation and snapshot.revision == self._revision
                    and snapshot.sample.payload.simulation_time == self._manager.elapsed_seconds)

    @staticmethod
    def _sample(manager, telemetry, cache):
        for identifier in manager.snapshots():
            sample = telemetry.sample(manager.get_machine(identifier), manager.elapsed_seconds)
            if sample is not None:
                cache[identifier] = sample

    @staticmethod
    def _machine(manager, identifier):
        try:
            return manager.get_machine(identifier)
        except KeyError:
            raise ServiceError(404, "unknown_machine", "Machine was not found") from None

    @staticmethod
    def _view(machine):
        observation = machine.get_process_observation()
        return MachineView(
            observation=observation.machine, product_type=observation.product_type,
            dataset_wear_minutes=observation.dataset_wear_minutes,
            completed_cycles=observation.completed_cycles, simulation_time=observation.simulation_time,
        )

    def _snapshot(self, manager):
        return SimulationView(simulation_time=manager.elapsed_seconds,
                              machines=[self._view(manager.get_machine(key)) for key in manager.snapshots()])

    def _ensure_open(self):
        if self._closed:
            raise ServiceError(503, "unavailable", "Simulation service is closed")

    def read(self, identifier=None, telemetry=False):
        with self._lock:
            self._ensure_open()
            if identifier is None:
                return self._snapshot(self._manager)
            machine = self._machine(self._manager, identifier)
            if telemetry:
                cached = self._cache[identifier]
                return TelemetryView(
                    simulation_time=self._manager.elapsed_seconds, payload=cached.payload,
                    compatibility=cached.compatibility, inference=cached.inference,
                )
            return self._view(machine)

    def execute(self, operation, identifier=None, request=None):
        with self._lock:
            self._ensure_open()
            if operation == "step" and request.seconds == 0:
                return self._snapshot(self._manager)
            manager, telemetry, cache = deepcopy((self._manager, self._telemetry, self._cache))
            try:
                if operation == "step":
                    if request.seconds > self.settings.max_step_seconds:
                        raise ServiceError(422, "step_limit", "Step exceeds configured maximum")
                    manager.step(request.seconds)
                    self._sample(manager, telemetry, cache)
                elif operation == "reset":
                    manager.reset()
                    telemetry.reset()
                    cache.clear()
                    self._sample(manager, telemetry, cache)
                else:
                    machine = self._machine(manager, identifier)
                    if operation == "start":
                        machine.start()
                    elif operation == "stop":
                        machine.stop()
                    elif operation == "controls":
                        if machine.get_observation().lifecycle.value not in ("OFFLINE", "RUNNING"):
                            raise ServiceError(409, "lifecycle_conflict", "Controls require OFFLINE or RUNNING")
                        if request.load is not None:
                            machine.set_load(request.load)
                        if request.rpm is not None:
                            machine.set_target_rpm(request.rpm)
                    elif operation == "faults":
                        machine.inject_fault(FaultSpec(
                            request.fault_id, identifier, FaultKind(request.kind), request.severity,
                            request.injection_time, request.progression_rate,
                        ))
                    elif operation == "maintenance":
                        machine.start_maintenance(MaintenancePlan(
                            MaintenanceKind(request.kind), request.duration_seconds,
                        ))
                    else:
                        raise ServiceError(400, "unsupported_operation", "Operation is unsupported")
            except (ValueError, ArithmeticError) as error:
                if operation == "step":
                    raise ServiceError(422, "simulation_rejected", "Simulation step could not be applied") from error
                raise ServiceError(409, "command_conflict", "Command conflicts with current machine state") from error
            # Response errors are internal failures and leave the candidate uncommitted.
            result = self._snapshot(manager) if identifier is None else self._view(machine)
            result.model_dump_json()
            generation = uuid4().hex if operation == "reset" else self.generation
            if self.history is not None:
                with self.history.transaction():
                    if operation == "reset":
                        self.history.add_generation(generation, "reset")
                    samples = {key: value for key, value in cache.items()
                               if operation == "reset" or value.payload.simulation_time !=
                               self._cache[key].payload.simulation_time}
                    self.history.append(self._telemetry_records(generation, samples))
                    self.history.append(self._event_records(generation, manager, operation, identifier, request))
            self.generation = generation
            self._revision += 1
            if operation == "reset" or (
                operation == "step" and manager.elapsed_seconds != self._manager.elapsed_seconds
                and all(item.payload.simulation_time == manager.elapsed_seconds for item in cache.values())
            ):
                self._sample_revision = self._revision
            self._manager, self._telemetry, self._cache = manager, telemetry, cache
            return result

    def close(self):
        with self._lock:
            self._closed = True
            self._cache.clear()
