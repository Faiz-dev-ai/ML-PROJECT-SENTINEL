"""Serialized transactions over private in-memory simulation state."""
from copy import deepcopy
from threading import RLock
from backend.schemas import MachineView, SimulationView, TelemetryView
from simulation.engine.manager import SimulationManager
from simulation.faults.fault_engine import FaultMachine
from simulation.faults.definitions import ProcessParameters, FaultKind, FaultSpec
from simulation.faults.failure_rules import FailureRules
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import MachineState, Environment
from simulation.maintenance.maintenance import MaintenanceKind, MaintenancePlan
from simulation.telemetry.service import TelemetryService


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
    def __init__(self, settings):
        self.settings = settings
        self._lock = RLock()
        self._manager = build_factory(settings)
        self._telemetry = TelemetryService(settings.sample_interval)
        self._cache = {}
        self._sample(self._manager, self._telemetry, self._cache)
        self._closed = False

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
            self._manager, self._telemetry, self._cache = manager, telemetry, cache
            return result

    def close(self):
        with self._lock:
            self._closed = True
            self._cache.clear()
