"""Run a single isolated plant. No HTTP, scheduler, inference or automatic repair."""

from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction

from backend.config import Settings
from backend.realtime.history import HistoryStore
from backend.schemas import ControlsRequest, MaintenanceRequest, SimulationView, StepRequest
from backend.services.simulation import SimulationService
from simulation.engine.manager import SimulationManager
from simulation.faults.failure_rules import FailureRules
from simulation.faults.fault_engine import FaultMachine
from simulation.machines.machine import Lifecycle

from .specification import DemandChange, ExperimentManifest, ExperimentSpec


def build_experiment_factory(specification: ExperimentSpec, *, instrument: bool = False) -> SimulationManager:
    """Build new plant state from canonical ordering and unmodified reference rules."""
    specification = ExperimentSpec.model_validate_json(specification.canonical_json())
    manager = SimulationManager()
    for machine in specification.machines:
        manager.register(FaultMachine(
            machine.machine_id, machine.physical, machine.initial_state, machine.environment,
            product_type=machine.product_type, process=machine.process, parameters=machine.fault_parameters,
            rules=FailureRules(enabled=frozenset(machine.enabled_rules)), seed=specification.seed,
            rng_strategy=specification.rng_strategy, initial_load=machine.initial_load,
            initial_target_rpm=machine.commanded_rpm, start_running=machine.start_running,
            initial_dataset_wear=machine.initial_dataset_wear,
            stopping_tolerance_rpm=machine.stopping_tolerance_rpm, instrument_experiment=instrument,
        ))
    for fault in specification.faults:
        manager.get_machine(fault.machine_id).inject_fault(fault)
    return manager


@dataclass(frozen=True)
class TrialStep:
    start_seconds: float
    observations: SimulationView
    applied: tuple[DemandChange, ...]
    skipped_lifecycle: tuple[DemandChange, ...]


class ExperimentTrial:
    """Fixed-step baseline state and private diagnostic access for a single trial."""

    def __init__(self, manifest: ExperimentManifest, service: SimulationService):
        self._manifest = manifest
        self._service = service
        spec = manifest.specification
        self._step = StepRequest(seconds=spec.timestep_seconds)
        interval = Fraction(str(spec.timestep_seconds))
        self._profile: dict[int, list[DemandChange]] = {}
        for change in spec.demand_profile:
            tick = int(Fraction(str(change.time_seconds)) / interval)
            self._profile.setdefault(tick, []).append(change)
        self._tick = 0

    @property
    def manifest(self):
        return self._manifest

    @property
    def generation(self):
        with self._service.integration_guard():
            return self._service.generation

    @property
    def history(self):
        return self._service.history

    def read(self):
        return self._service.read()

    def telemetry(self, machine_id):
        return self._service.read(machine_id, telemetry=True)

    def diagnostics(self, machine_id):
        return self._service.fault_snapshot(machine_id)

    def reset(self):
        with self._service.integration_guard():
            result = self._service.execute("reset")
            self._tick = 0
            return result

    def maintain(self, machine_id: str, kind: str, seconds: float):
        self._service.execute("maintenance", machine_id, MaintenanceRequest(kind=kind, duration_seconds=seconds))

    def restart(self, machine_id: str, rpm: float):
        with self._service.recording_transaction():
            self._service.execute("controls", machine_id, ControlsRequest(rpm=rpm))
            self._service.execute("start", machine_id)

    def advance(self) -> TrialStep:
        with self._service.integration_guard():
            if self._tick >= self.manifest.specification.step_count:
                raise ValueError("Trial reached its planned horizon")

            start_seconds = self._service.read().simulation_time
            applied, skipped = [], []
            with self._service.recording_transaction():
                for change in self._profile.get(self._tick, ()):
                    machine = self._service.read(change.machine_id)
                    if machine.observation.lifecycle not in (Lifecycle.RUNNING, Lifecycle.OFFLINE):
                        skipped.append(change)
                        continue
                    self._service.execute("controls", change.machine_id, ControlsRequest(load=change.load))
                    applied.append(change)

                result = self._service.execute("step", request=self._step)
            self._tick += 1
            return TrialStep(start_seconds, result, tuple(applied), tuple(skipped))


@contextmanager
def open_trial(specification: ExperimentSpec, *, instrument: bool = False):
    """Each call owns a new simulation generation and disposable SQLite connection."""
    manifest = specification.manifest()
    settings = Settings(
        machine_count=len(specification.machines), sample_interval=specification.timestep_seconds,
        max_step_seconds=specification.timestep_seconds,
    )
    history = HistoryStore(settings.history_database)
    service = None
    try:
        service = SimulationService(
            settings, history, manager_factory=lambda: build_experiment_factory(manifest.specification, instrument=instrument),
        )
        yield ExperimentTrial(manifest, service)
    finally:
        try:
            if service is not None:
                service.close()
        finally:
            history.close()
