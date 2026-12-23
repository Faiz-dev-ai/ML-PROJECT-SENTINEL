"""A controllable machine that delegates every physics step to F02."""
from dataclasses import dataclass, replace
from enum import Enum

from simulation.models.configuration import MachineConfiguration
from simulation.models.coupled_physics import StepResult, calculate_step
from simulation.models.state import Environment, MachineState, OperatingInputs
from simulation.physics._validation import nonnegative


class Lifecycle(str, Enum):
    """Primary lifecycle; F04 states are used by the optional fault layer."""
    OFFLINE = "OFFLINE"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    FAILED = "FAILED"
    MAINTENANCE = "MAINTENANCE"


@dataclass(frozen=True)
class MachineSnapshot:
    """Isolated immutable view; rate quantities describe the latest step."""
    machine_id: str
    configuration: MachineConfiguration
    state: MachineState
    requested_load: float
    commanded_rpm: float
    environment: Environment
    lifecycle: Lifecycle
    latest: StepResult | None


class Machine:
    """Own one machine's runtime state; all durations are simulation seconds.

    Initial lifecycle defaults to OFFLINE and requires a stationary spindle.
    The positive stopping tolerance (RPM) is a numerical approximation to
    first-order speed decay, which otherwise never reaches zero exactly.
    """

    def __init__(
        self, machine_id: str, configuration: MachineConfiguration,
        initial_state: MachineState, environment: Environment,
        *, initial_load: float = 0.0, initial_target_rpm: float | None = None,
        stopping_tolerance_rpm: float = 1.0, start_running: bool = False,
    ) -> None:
        if not isinstance(machine_id, str) or not machine_id.strip():
            raise ValueError("machine_id must be a non-empty string")
        if not isinstance(configuration, MachineConfiguration):
            raise TypeError("configuration must be MachineConfiguration")
        if not isinstance(initial_state, MachineState):
            raise TypeError("initial_state must be MachineState")
        if not isinstance(start_running, bool):
            raise TypeError("start_running must be bool")
        if not start_running and initial_state.actual_rpm != 0:
            raise ValueError("an OFFLINE machine must start at zero RPM")
        if not isinstance(environment, Environment):
            raise TypeError("environment must be Environment")
        target = configuration.nominal_rpm if initial_target_rpm is None else initial_target_rpm
        OperatingInputs(target, initial_load, start_running)
        if start_running and target == 0:
            raise ValueError("a RUNNING machine requires a positive target RPM")
        nonnegative("stopping_tolerance_rpm", stopping_tolerance_rpm)
        if stopping_tolerance_rpm == 0:
            raise ValueError("stopping_tolerance_rpm must be positive")
        self._id = machine_id
        self._configuration = configuration
        self._initial_lifecycle = Lifecycle.RUNNING if start_running else Lifecycle.OFFLINE
        self._initial_state = initial_state
        self._initial_environment = environment
        self._initial_load = initial_load
        self._initial_target_rpm = target
        self._tolerance = stopping_tolerance_rpm
        self.reset()

    @property
    def machine_id(self) -> str:
        return self._id

    @property
    def configuration(self) -> MachineConfiguration:
        return self._configuration

    def get_state(self) -> MachineSnapshot:
        """Return immutable values without exposing a mutable state container."""
        return MachineSnapshot(self._id, self._configuration, self._state,
                               self._load, self._target_rpm, self._environment,
                               self._lifecycle, self._latest)

    def start(self) -> None:
        """Enter RUNNING only from OFFLINE with a positive target RPM."""
        if self._lifecycle is not Lifecycle.OFFLINE:
            raise ValueError("start requires OFFLINE")
        if self._target_rpm == 0:
            raise ValueError("start requires a positive target RPM")
        self._lifecycle = Lifecycle.RUNNING

    def stop(self) -> None:
        """Disengage cutting and request zero RPM immediately."""
        if self._lifecycle is not Lifecycle.RUNNING:
            raise ValueError("stop requires RUNNING")
        self._lifecycle = Lifecycle.STOPPING
        self._target_rpm = 0.0

    def set_load(self, load: float) -> None:
        """Set normalized demand [0,1] while OFFLINE or RUNNING."""
        OperatingInputs(self._target_rpm, load, False)
        if self._lifecycle is Lifecycle.STOPPING:
            raise ValueError("cannot change load while STOPPING")
        self._load = load

    def set_target_rpm(self, rpm: float) -> None:
        """Set non-negative RPM; RUNNING requires a positive request."""
        OperatingInputs(rpm, self._load, False)
        if self._lifecycle is Lifecycle.STOPPING:
            raise ValueError("cannot change target while STOPPING")
        if self._lifecycle is Lifecycle.RUNNING and rpm == 0:
            raise ValueError("use stop() to request zero RPM")
        self._target_rpm = rpm

    def set_environment(self, environment: Environment) -> None:
        """Replace ambient input after validation; available while stopped."""
        if not isinstance(environment, Environment):
            raise TypeError("environment must be Environment")
        self._environment = environment

    def _preview(self, delta_time: float) -> MachineSnapshot:
        """Compute an isolated candidate; never mutate machine state."""
        nonnegative("delta_time", delta_time)
        if delta_time == 0:
            return self.get_state()
        target = self._target_rpm if self._lifecycle is Lifecycle.RUNNING else 0.0
        inputs = OperatingInputs(target, self._load,
                                 self._lifecycle is Lifecycle.RUNNING)
        result = calculate_step(self._state, self._configuration, inputs,
                                self._environment, delta_time)
        lifecycle = self._lifecycle
        if lifecycle is Lifecycle.STOPPING and result.state.actual_rpm <= self._tolerance:
            lifecycle = Lifecycle.OFFLINE
            result = replace(result, state=replace(result.state, actual_rpm=0.0),
                             torque=0.0, mechanical_power=0.0, heat_generated=0.0)
        return MachineSnapshot(self._id, self._configuration, result.state,
                               self._load, self._target_rpm, self._environment,
                               lifecycle, result)

    def _commit(self, candidate: MachineSnapshot) -> None:
        self._state = candidate.state
        self._lifecycle = candidate.lifecycle
        self._latest = candidate.latest

    def step(self, delta_time: float) -> MachineSnapshot:
        """Atomically calculate and persist one machine step."""
        candidate = self._preview(delta_time)
        self._commit(candidate)
        return self.get_state()

    def reset(self) -> None:
        """Restore initial state, requests, environment and lifecycle."""
        self._state = self._initial_state
        self._load = self._initial_load
        self._target_rpm = self._initial_target_rpm
        self._environment = self._initial_environment
        self._lifecycle = self._initial_lifecycle
        self._latest: StepResult | None = None
