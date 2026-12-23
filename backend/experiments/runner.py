"""One worker owns baseline trials. It never receives the interactive application."""

from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
import json
import logging
from pathlib import Path
from threading import Event, Thread

from backend.services.simulation import ServiceError
from simulation.faults.definitions import FaultStatus
from simulation.machines.machine import Lifecycle
from simulation.telemetry.compatibility import CompatibilityStatus

from .plans import TrialPlan, make_plans, source_identity
from .store import ExperimentStore, ExperimentStorageError, event
from .trial import open_trial

LOG = logging.getLogger(__name__)


class ExperimentRunner:
    def __init__(self, database, source_revision=None, *, interactive_database=":memory:"):
        if database != ":memory:" and interactive_database != ":memory:" and Path(database).resolve() == Path(interactive_database).resolve():
            raise ValueError("Experiment and interactive history databases must be separate")
        self.revision, self.source_dirty = source_identity(source_revision)
        self.store = ExperimentStore(database)
        self._wake = Event()
        self._shutdown = Event()
        self._unavailable = Event()
        try:
            self.store.recover_interrupted()
            self._worker = Thread(target=self._run, name="sentinel-experiment-worker", daemon=True)
            self._worker.start()
        except BaseException:
            self.store.close()
            raise

    def validate(self, request):
        if self.revision is None:
            raise ServiceError(503, "source_revision_unavailable", "Configure SENTINEL_EXPERIMENT_SOURCE_REVISION")
        try:
            return make_plans(request, self.revision, self.source_dirty)
        except ValueError as error:
            raise ServiceError(422, "invalid_experiment", str(error)) from error

    def _ensure_worker(self):
        if self._unavailable.is_set() or self._shutdown.is_set():
            raise ServiceError(503, "experiment_worker_unavailable", "Experiment worker is unavailable")

    def create(self, request):
        self._ensure_worker()
        plans = self.validate(request)
        return self.store.create(request.name, request.configuration.scenario_id, plans)

    def start(self, identifier):
        self._ensure_worker()
        if self.revision is None:
            raise ServiceError(503, "source_revision_unavailable", "Configure SENTINEL_EXPERIMENT_SOURCE_REVISION")
        # Plans are immutable after creation. The queue still checks lifecycle atomically.
        experiment = self.store.get(identifier)
        if any(trial["source_revision"] != self.revision for trial in experiment["trials"]):
            raise ServiceError(409, "experiment_revision_mismatch",
                               "This experiment was saved under a different source revision. Create a new experiment.")
        result = self.store.queue(identifier)
        self._wake.set()
        return result

    def cancel(self, identifier):
        result = self.store.cancel(identifier)
        self._wake.set()
        return result

    def close(self):
        self._shutdown.set()
        self._wake.set()
        self._worker.join()
        self.store.close()

    def _run(self):
        current = None
        try:
            while not self._shutdown.is_set():
                self._wake.clear()
                current = self.store.claim()
                if current is None:
                    self._wake.wait()
                    continue
                self._execute(current)
                current = None
        except Exception:
            self._unavailable.set()
            LOG.exception("Experiment worker stopped after a storage or orchestration error")
            if current is not None:
                try:
                    self.store.interrupt(current)
                except Exception:
                    LOG.exception("Could not mark interruption. The next startup will retry recovery")

    def _execute(self, experiment_id):
        for pending in self.store.pending_trials(experiment_id):
            if self._shutdown.is_set() or self.store.cancellation_pending(experiment_id):
                break
            trial_id = pending["id"]
            try:
                self._run_trial(experiment_id, trial_id, TrialPlan.model_validate_json(json.dumps(pending["plan"])))
            except ExperimentStorageError:
                raise
            except Exception:
                LOG.exception("Baseline trial %s failed", trial_id)
                self.store.finish_trial(experiment_id, trial_id, "failed", "execution_error", "Simulation rejected trial execution")
        if self._shutdown.is_set() or self.store.cancellation_pending(experiment_id):
            self.store.interrupt(experiment_id, shutdown=self._shutdown.is_set())

    def _run_trial(self, experiment_id, trial_id, plan):
        spec = plan.manifest.specification
        with open_trial(spec, instrument=True) as trial:
            if trial.manifest != plan.manifest:
                raise RuntimeError("Worker manifest differs from the saved manifest")
            machine_ids = tuple(item.machine_id for item in spec.machines)
            cursor = PlantEvents(machine_ids)
            events = [event("TRIAL_STARTED", 0)]
            events.extend(cursor.poll(trial))
            if not self.store.begin_trial(experiment_id, trial_id, trial.generation, events):
                return
            policy = TrialRecovery(plan)
            timestep = Fraction(str(spec.timestep_seconds))
            cadence = Fraction(str(spec.inference_interval_seconds)) if spec.inference_interval_seconds is not None else None
            next_sample = cadence
            reason = "horizon"
            trace = sha256()
            for index in range(1, spec.step_count + 1):
                if self._shutdown.is_set():
                    self.store.finish_trial(experiment_id, trial_id, "failed", "shutdown", "Process shut down during execution")
                    return
                if self.store.cancellation_pending(experiment_id):
                    self.store.finish_trial(experiment_id, trial_id, "cancelled", "cancelled")
                    return
                policy.apply(trial)
                events = cursor.poll(trial)
                outcome = trial.advance()
                elapsed = outcome.observations.simulation_time
                events.extend(_demand_events(outcome))
                events.extend(cursor.poll(trial))
                if cadence is not None and next_sample is not None and timestep * index >= next_sample:
                    events.extend(_sampling_opportunities(trial, machine_ids, elapsed))
                    next_sample = (timestep * index // cadence + 1) * cadence
                reached_failure = plan.stopping == "first_failure" and any(row["kind"] == "FAILURE" for row in events)
                if reached_failure or index == spec.step_count:
                    events.extend(_terminal_observations(outcome.observations))
                events.sort(key=lambda row: row["simulation_time"])
                trace.update(json.dumps(outcome.observations.model_dump(mode="json"), sort_keys=True,
                                        separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n")
                self.store.record_step(experiment_id, trial_id, index, elapsed, events, trace.hexdigest())
                if reached_failure:
                    reason = "first_failure"
                    break
            self.store.finish_trial(experiment_id, trial_id, "completed", reason)


class PlantEvents:
    def __init__(self, machine_ids):
        self.cursors = dict.fromkeys(machine_ids, 0)

    def poll(self, trial):
        rows = []
        for machine, offset in self.cursors.items():
            source = trial.diagnostics(machine).events
            for item in source[offset:]:
                data = asdict(item)
                timestamp = data.pop("simulation_time")
                kind = data.pop("event_type")
                rows.append(event(kind, timestamp, machine, data))
            self.cursors[machine] = len(source)
        return sorted(rows, key=lambda row: row["simulation_time"])


def _terminal_observations(snapshot):
    for row in snapshot.machines:
        plant = row.observation
        yield event("FINAL_OBSERVATION", snapshot.simulation_time, plant.machine_id, {
            "lifecycle": plant.lifecycle.value, "actual_rpm": plant.state.actual_rpm,
            "torque_nm": plant.latest.torque if plant.latest else None,
            "temperature_k": plant.state.process_temperature, "requested_load": plant.requested_load,
            "dataset_wear_minutes": row.dataset_wear_minutes,
        })


def _sampling_opportunities(trial, machine_ids, elapsed):
    for machine in machine_ids:
        sample = trial.telemetry(machine)
        if sample.inference.eligible and sample.payload.simulation_time == elapsed:
            yield event("ELIGIBLE_SAMPLE", elapsed, machine, {
                "within_observed_ranges": sample.compatibility.status is CompatibilityStatus.WITHIN_OBSERVED_RANGES,
            })


def _demand_events(outcome):
    for kind, commands in (("DEMAND_APPLIED", outcome.applied), ("DEMAND_SKIPPED", outcome.skipped_lifecycle)):
        for demand in commands:
            yield event(kind, outcome.start_seconds, demand.machine_id, {
                "requested_load": demand.load, "scheduled_seconds": demand.time_seconds,
            })


class TrialRecovery:
    """One configured service attempt per bay. Use the existing plant restrictions."""

    def __init__(self, plan):
        self.policy = plan.recovery
        self.machines = plan.manifest.specification.machines
        self._serviced = set()
        self._restarted = set()

    def apply(self, trial):
        if self.policy is None:
            return
        for machine in self.machines:
            identifier = machine.machine_id
            state = trial.diagnostics(identifier)
            lifecycle = state.machine.lifecycle
            if state.machine.state.actual_rpm != 0:
                continue
            needs_service = lifecycle is Lifecycle.FAILED or (
                lifecycle is Lifecycle.OFFLINE and state.tool_replacement_due
            )
            if needs_service and identifier not in self._serviced:
                trial.maintain(identifier, self.policy.kind, self.policy.duration_seconds)
                self._serviced.add(identifier)
            elif (self.policy.restart and lifecycle is Lifecycle.OFFLINE and identifier in self._serviced
                  and identifier not in self._restarted and machine.commanded_rpm > 0
                  and not state.tool_replacement_due
                  and not any(fault.status is FaultStatus.ACTIVE and fault.severity > 0 for fault in state.faults)):
                trial.restart(identifier, machine.commanded_rpm)
                self._restarted.add(identifier)
