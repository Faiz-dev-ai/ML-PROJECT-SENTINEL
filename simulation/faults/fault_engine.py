"""Optional fault-aware machine with transactional preview and seeded randomness."""
from copy import deepcopy
from dataclasses import dataclass, replace
import math

from simulation.machines.machine import Lifecycle, Machine, MachineSnapshot
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import Environment, MachineState
from simulation.physics._validation import nonnegative
from simulation.maintenance.maintenance import MaintenanceKind, MaintenancePlan
from .definitions import FaultKind, FaultParameters, FaultSpec, FaultStatus, ProcessParameters
from .failure_rules import FailureRules, assess_deterministic
from .random_streams import FaultRandomStreams, RNGStrategy
from .fault_state import FailureMeasurements, FaultEvent, FaultState


@dataclass(frozen=True)
class FaultSnapshot:
    """Internal ground truth; never pass faults/events/conditions to ML."""
    machine: MachineSnapshot
    simulation_time: float
    product_type: str
    process_progress_seconds: float
    completed_cycles: int
    dataset_wear_minutes: float
    tool_degradation: float
    faults: tuple[FaultState, ...]
    warnings: tuple[str, ...]
    failure_conditions: tuple[str, ...]
    tool_replacement_due: bool
    maintenance: MaintenancePlan | None
    maintenance_remaining_seconds: float
    events: tuple[FaultEvent, ...]


@dataclass(frozen=True)
class ProcessObservation:
    """Observable process counters, excluding fault and maintenance truth."""
    machine: MachineSnapshot
    product_type: str
    dataset_wear_minutes: float
    completed_cycles: int
    simulation_time: float


class FaultMachine(Machine):
    """F03 machine extended with F04 ground truth, cycle wear and repair.

    One preview deep-copies all mutable runtime, including RNG and history.
    The F03 manager commits clones only after every preview succeeds.
    """

    def __init__(
        self, machine_id: str, configuration: MachineConfiguration,
        initial_state: MachineState, environment: Environment,
        *, product_type: str, process: ProcessParameters,
        parameters: FaultParameters | None = None,
        rules: FailureRules | None = None, seed: int = 0,
        initial_load: float = 0.0, initial_target_rpm: float | None = None,
        stopping_tolerance_rpm: float = 1.0, start_running: bool = False,
        initial_dataset_wear: float = 0.0, rng_strategy: RNGStrategy = "legacy-v1",
        instrument_experiment: bool = False,
    ) -> None:
        if product_type not in ("L", "M", "H"):
            raise ValueError("product_type must be L, M or H")
        if not isinstance(process, ProcessParameters):
            raise TypeError("process must be ProcessParameters")
        if parameters is not None and not isinstance(parameters, FaultParameters):
            raise TypeError("parameters must be FaultParameters")
        if rules is not None and not isinstance(rules, FailureRules):
            raise TypeError("rules must be FailureRules")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise TypeError("seed must be an integer")
        self._product_type = product_type
        self._process = process
        self._parameters = parameters or FaultParameters()
        self._rules = rules or FailureRules()
        nonnegative("initial dataset wear", initial_dataset_wear)
        self._initial_dataset_wear = initial_dataset_wear
        self._seed = seed
        self._rng_strategy = rng_strategy
        self._instrument_experiment = instrument_experiment
        self._initial_faults: tuple[FaultSpec, ...] = ()
        super().__init__(
            machine_id, configuration, initial_state, environment,
            initial_load=initial_load, initial_target_rpm=initial_target_rpm,
            stopping_tolerance_rpm=stopping_tolerance_rpm, start_running=start_running,
        )

    def reset(self) -> None:
        """Restore initial F03 state, scheduled faults and seeded RNG."""
        super().reset()
        self._time = 0.0
        self._faults = {spec.fault_id: FaultState(spec, spec.severity, FaultStatus.SCHEDULED)
                        for spec in self._initial_faults}
        self._progress = 0.0
        self._cycles = 0
        self._wear = self._initial_dataset_wear
        self._tool_degradation = 0.0
        self._conditions: tuple[str, ...] = ()
        self._warnings: tuple[str, ...] = ()
        self._replacement_due = False
        self._maintenance: MaintenancePlan | None = None
        self._maintenance_remaining = 0.0
        self._events: tuple[FaultEvent, ...] = ()
        self._random = FaultRandomStreams(self._seed, self.machine_id, self._rng_strategy)
        self._twf_threshold = self._random.initial_tool.uniform(
            self._rules.twf_min_minutes, self._rules.twf_max_minutes
        )
        self._twf_checked = False
        self._productive = False
        if self._instrument_experiment:
            self._record_lifecycle()
            if self._lifecycle is Lifecycle.RUNNING:
                self._event("MACHINE_STARTED", "initialized running")

    def get_state(self) -> FaultSnapshot:
        """Return internal ground truth, including hidden fault information."""
        return FaultSnapshot(
            super().get_state(), self._time, self._product_type, self._progress,
            self._cycles, self._wear, self._tool_degradation,
            tuple(self._faults.values()), self._warnings, self._conditions, self._replacement_due,
            self._maintenance, self._maintenance_remaining, self._events,
        )

    def get_observation(self) -> MachineSnapshot:
        """Return only mathematical machine values, without hidden fault truth."""
        return super().get_state()

    def get_process_observation(self) -> ProcessObservation:
        """Expose process measurements without internal fault state."""
        return ProcessObservation(
            self.get_observation(), self._product_type, self._wear, self._cycles, self._time
        )

    def _event(
        self, kind: str, details: str, *,
        conditions: tuple[str, ...] = (),
        measurements: FailureMeasurements | None = None,
        planned_duration_seconds: float | None = None,
    ) -> None:
        self._events += (FaultEvent(
            self._time, kind, details, conditions, measurements, planned_duration_seconds,
        ),)

    def _record_lifecycle(self) -> None:
        if self._instrument_experiment:
            self._event("LIFECYCLE", self._lifecycle.value)

    def _record_productive(self, active: bool) -> None:
        if self._instrument_experiment and active != self._productive:
            self._productive = active
            self._event("PRODUCTIVE_START" if active else "PRODUCTIVE_END", "cutting")

    def inject_fault(self, spec: FaultSpec) -> None:
        """Schedule a fault at absolute simulation seconds; reset replays it."""
        if not isinstance(spec, FaultSpec):
            raise TypeError("spec must be FaultSpec")
        if spec.machine_id != self.machine_id:
            raise ValueError("fault targets another machine")
        if spec.fault_id in self._faults:
            raise ValueError("duplicate fault_id")
        if spec.injection_time < self._time:
            raise ValueError("injection time is in the past")
        self._initial_faults += (spec,)
        self._faults[spec.fault_id] = FaultState(
            spec, spec.severity, FaultStatus.SCHEDULED
        )

    def start(self) -> None:
        if self._replacement_due or any(
            fault.status is FaultStatus.ACTIVE and fault.severity > 0
            for fault in self._faults.values()
        ):
            raise ValueError("unresolved blocking fault or tool replacement")
        super().start()
        self._record_lifecycle()
        if self._instrument_experiment:
            self._event("MACHINE_STARTED", "start command accepted")

    def stop(self) -> None:
        super().stop()
        self._record_productive(False)
        self._record_lifecycle()
        self._progress = 0.0  # partial process is abandoned, never credited
        self._event("STOP_REQUESTED", "cutting disengaged")

    def start_maintenance(self, plan: MaintenancePlan) -> None:
        """Begin targeted work only after the spindle has stopped."""
        if not isinstance(plan, MaintenancePlan):
            raise TypeError("plan must be MaintenancePlan")
        if self._lifecycle not in (Lifecycle.FAILED, Lifecycle.OFFLINE) or self._state.actual_rpm != 0:
            raise ValueError("maintenance requires FAILED/OFFLINE and zero RPM")
        self._lifecycle = Lifecycle.MAINTENANCE
        self._maintenance = plan
        self._maintenance_remaining = plan.duration_seconds
        self._target_rpm = 0.0
        self._progress = 0.0
        self._record_lifecycle()
        self._event(
            "MAINTENANCE_STARTED", plan.kind.value,
            planned_duration_seconds=plan.duration_seconds if self._instrument_experiment else None,
        )

    def _activate_due(self) -> None:
        for key, fault in tuple(self._faults.items()):
            if fault.status is FaultStatus.SCHEDULED and fault.spec.injection_time <= self._time:
                self._faults[key] = replace(fault, status=FaultStatus.ACTIVE)
                self._event("FAULT_INJECTED", key)

    def _effective_configuration(self) -> tuple[MachineConfiguration, float]:
        """Multiplicative same-kind effects commute; no direct sensor edits."""
        cooling = speed = slowdown = torque = 1.0
        p = self._parameters
        for fault in self._faults.values():
            if fault.status is not FaultStatus.ACTIVE:
                continue
            severity = fault.severity
            if fault.spec.kind is FaultKind.COOLING:
                cooling *= 1 - p.cooling_loss_fraction * severity
            elif fault.spec.kind is FaultKind.OVERLOAD:
                torque *= 1 + p.overload_gain * severity
            elif fault.spec.kind is FaultKind.ROTATIONAL:
                speed *= 1 - p.speed_loss_fraction * severity
                slowdown *= 1 + p.response_slowdown * severity
        torque *= 1 + p.tool_torque_gain * self._tool_degradation
        config = replace(
            self._configuration,
            cooling_conductance=self._configuration.cooling_conductance * cooling,
            torque_coefficient=self._configuration.torque_coefficient * torque,
            speed_time_constant=self._configuration.speed_time_constant * slowdown,
        )
        target = self._target_rpm * speed
        nonnegative("effective target RPM", target)
        return config, target

    def _advance_physics(self, delta_time: float) -> bool:
        """Call F02 math with effective parameters; return cutting eligibility."""
        config, target = self._effective_configuration()
        if self._lifecycle in (Lifecycle.FAILED, Lifecycle.MAINTENANCE):
            # A disabled drive coasts thermally but produces no shaft output.
            config = replace(
                config, baseline_torque=0.0, torque_coefficient=0.0,
                heat_fraction=0.0,
            )
        base_config, base_target = self._configuration, self._target_rpm
        try:
            self._configuration, self._target_rpm = config, target
            candidate = super()._preview(delta_time)
        finally:
            self._configuration, self._target_rpm = base_config, base_target
        super()._commit(candidate)
        if self._lifecycle in (Lifecycle.FAILED, Lifecycle.MAINTENANCE) and self._state.actual_rpm <= self._tolerance:
            self._state = replace(self._state, actual_rpm=0.0)
            self._latest = replace(
                self._latest, state=self._state, torque=0.0,
                mechanical_power=0.0, heat_generated=0.0,
            )
        return (self._lifecycle is Lifecycle.RUNNING and self._load > 0
                and self._state.actual_rpm > 0)

    def _progress_faults(self, delta_time: float, active: bool) -> None:
        if not active:
            return
        tool_severity = 0.0
        for key, fault in tuple(self._faults.items()):
            if fault.status is not FaultStatus.ACTIVE:
                continue
            value = fault.severity + fault.spec.progression_rate * delta_time
            nonnegative("progressed severity", value)
            severity = min(1.0, value)
            self._faults[key] = replace(fault, severity=severity)
            if self._instrument_experiment:
                if fault.severity < self._parameters.warning_severity <= severity:
                    self._event("FAULT_PROGRESSION_MILESTONE", f"{key}:warning_severity")
                if fault.severity < 1 and severity == 1:
                    self._event("FAULT_PROGRESSION_MILESTONE", f"{key}:severity_saturated")
            if fault.spec.kind is FaultKind.TOOL:
                tool_severity += severity
        increment = tool_severity * self._parameters.tool_degradation_rate * delta_time
        nonnegative("tool degradation increment", increment)
        self._tool_degradation += increment
        nonnegative("tool degradation", self._tool_degradation)

    def _update_warnings(self) -> None:
        self._warnings = tuple(
            fault.spec.fault_id for fault in self._faults.values()
            if fault.status is FaultStatus.ACTIVE
            and fault.severity >= self._parameters.warning_severity
        )

    def _complete_cycle(self) -> tuple[str, ...]:
        self._progress = 0.0
        self._cycles += 1
        self._wear += self._process.increment(self._product_type)
        nonnegative("dataset wear", self._wear)
        self._event("PROCESS_COMPLETED", self._product_type)
        stochastic = []
        if "TWF" in self._rules.enabled and not self._twf_checked and self._wear >= self._twf_threshold:
            self._twf_checked = True
            if self._random.twf_decision.random() < self._rules.twf_failure_probability:
                stochastic.append("TWF")
            else:
                self._replacement_due = True
                self.stop()
                self._event("TOOL_REPLACEMENT_DUE", "threshold reached without failure")
        if "RNF" in self._rules.enabled and self._random.rnf_cycle.random() < self._rules.rnf_probability_per_cycle:
            stochastic.append("RNF")
        return tuple(stochastic)

    def _assess(self, active: bool, stochastic: tuple[str, ...]) -> None:
        """Evaluate all eligible conditions once, recording pre-shutdown values."""
        eligible = active and self._lifecycle in (Lifecycle.RUNNING, Lifecycle.STOPPING)
        flags = assess_deterministic(
            self._rules, active=eligible,
            temperature_k=self._state.process_temperature,
            ambient_k=self._environment.ambient_temperature,
            rpm=self._state.actual_rpm, power_w=self._latest.mechanical_power,
            torque_nm=self._latest.torque, wear_minutes=self._wear,
            product_type=self._product_type,
        )
        physical = (
            ("PHYSICAL_OVERHEAT",)
            if self._parameters.physical_overheat_k is not None
            and self._state.process_temperature >= self._parameters.physical_overheat_k
            and self._lifecycle is not Lifecycle.MAINTENANCE
            else ()
        )
        found = tuple(dict.fromkeys(flags + stochastic + physical))
        new = tuple(flag for flag in found if flag not in self._conditions)
        if not new:
            return
        measurements = FailureMeasurements(
            self._state.actual_rpm, self._latest.torque,
            self._latest.mechanical_power, self._state.process_temperature,
            self._environment.ambient_temperature, self._wear,
            self._state.tool_usage_minutes,
        )
        already_failed = self._lifecycle is Lifecycle.FAILED
        self._conditions = tuple(dict.fromkeys(self._conditions + new))
        self._lifecycle = Lifecycle.FAILED
        if not already_failed:
            self._record_productive(False)
            self._record_lifecycle()
        self._target_rpm = 0.0
        self._progress = 0.0
        self._latest = replace(
            self._latest, torque=0.0, mechanical_power=0.0,
            heat_generated=0.0,
        )
        self._event(
            "FAILURE_CONDITION" if already_failed else "FAILURE",
            ",".join(new), conditions=self._conditions,
            measurements=measurements,
        )

    def _finish_maintenance(self) -> None:
        kind = self._maintenance.kind
        repaired = {
            MaintenanceKind.REPLACE_TOOL: {FaultKind.TOOL},
            MaintenanceKind.REPAIR_COOLING: {FaultKind.COOLING},
            MaintenanceKind.REPAIR_MECHANICAL: {FaultKind.OVERLOAD, FaultKind.ROTATIONAL},
            MaintenanceKind.GENERAL_RECOVERY: set(),
        }[kind]
        for key, fault in tuple(self._faults.items()):
            if fault.status is FaultStatus.ACTIVE and fault.spec.kind in repaired:
                self._faults[key] = replace(fault, status=FaultStatus.REPAIRED)
        if kind is MaintenanceKind.REPLACE_TOOL:
            self._wear = 0.0
            self._tool_degradation = 0.0
            self._replacement_due = False
            self._twf_threshold = self._random.replacement_tool.uniform(
                self._rules.twf_min_minutes, self._rules.twf_max_minutes
            )
            self._twf_checked = False
            if self._instrument_experiment:
                self._event("TOOL_REPLACED", kind.value)
        self._maintenance = None
        self._maintenance_remaining = 0.0
        self._conditions = ()
        self._lifecycle = Lifecycle.OFFLINE
        self._event("MAINTENANCE_COMPLETED", kind.value)
        self._record_lifecycle()
        if not self._replacement_due and not any(
            f.status is FaultStatus.ACTIVE and f.severity > 0
            for f in self._faults.values()
        ):
            self._event("RECOVERED", kind.value)

    def _advance(self, delta_time: float) -> None:
        nonnegative("delta_time", delta_time)
        if delta_time == 0:
            return
        end = self._time + delta_time
        nonnegative("simulation time", end)
        # Preserve the F02 per-call Euler restriction, even if events split it.
        ratio = (self._configuration.cooling_conductance / self._configuration.thermal_capacity) * delta_time
        nonnegative("cooling ratio", ratio)
        if ratio > 1:
            raise ValueError("unsupported time step: cooling ratio must be <= 1")
        while self._time < end:
            self._activate_due()
            active_request = self._lifecycle is Lifecycle.RUNNING and self._load > 0
            boundary = end
            interval = self._parameters.assessment_interval_seconds
            grid_index = math.floor(self._time / interval) + 1
            grid_time = grid_index * interval
            if grid_time <= self._time:
                # Division can round down at a grid point already reached.
                grid_time = (grid_index + 1) * interval
            boundary = min(boundary, grid_time)
            for fault in self._faults.values():
                if fault.status is FaultStatus.SCHEDULED and self._time < fault.spec.injection_time < boundary:
                    boundary = fault.spec.injection_time
            if active_request:
                boundary = min(boundary, self._time + self._process.duration_seconds - self._progress)
            if self._maintenance is not None:
                boundary = min(boundary, self._time + self._maintenance_remaining)
            span = boundary - self._time
            if span <= 0:
                raise ValueError("time step cannot advance at this precision")
            previous_lifecycle = self._lifecycle
            active = self._advance_physics(span)
            # The F02 endpoint approximation attributes cutting to the whole span.
            self._record_productive(active)
            self._time = boundary
            if self._lifecycle is not previous_lifecycle:
                self._record_lifecycle()
            self._progress_faults(span, active)
            self._update_warnings()
            stochastic: tuple[str, ...] = ()
            if active:
                self._progress += span
                if self._progress >= self._process.duration_seconds - 1e-10:
                    stochastic = self._complete_cycle()
            if self._maintenance is not None:
                self._maintenance_remaining -= span
                if self._maintenance_remaining <= 1e-10:
                    self._finish_maintenance()
            self._assess(active, stochastic)
            self._activate_due()
            self._update_warnings()

    def _preview(self, delta_time: float) -> "FaultMachine":
        nonnegative("delta_time", delta_time)
        candidate = deepcopy(self)
        candidate._advance(delta_time)
        return candidate

    def _commit(self, candidate: "FaultMachine") -> None:
        self.__dict__.update(candidate.__dict__)
