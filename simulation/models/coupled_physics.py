"""One pure mathematical step; no persistent machine or scheduling."""
from dataclasses import dataclass
from simulation.physics._validation import nonnegative
from simulation.physics.operating_load import calculate_running_torque
from simulation.physics.rotational_dynamics import update_rotational_speed
from simulation.physics.mechanics import calculate_mechanical_power
from simulation.physics.energy import calculate_heat_generation
from simulation.physics.thermal import calculate_heat_transfer, update_temperature
from simulation.physics.degradation import accumulate_usage
from .configuration import MachineConfiguration
from .state import MachineState, OperatingInputs, Environment


@dataclass(frozen=True)
class StepResult:
    """Updated state and step quantities: torque N m; power/heat rates W."""
    state: MachineState
    torque: float
    mechanical_power: float
    heat_generated: float
    heat_removed: float


def calculate_step(state: MachineState, configuration: MachineConfiguration,
                   inputs: OperatingInputs, environment: Environment,
                   delta_time: float) -> StepResult:
    """Advance seconds using endpoint RPM and old temperature heat removal.

    Inputs are constant over the interval. Reject cooling ratios above 1
    to ensure monotonic linear relaxation; zero duration/conductance allowed.
    Cutting requires positive endpoint RPM, positive demand and engagement.
    Spinning without cutting uses baseline torque; zero RPM uses zero torque.
    Endpoint cutting status approximates engagement for the whole interval.
    """
    for value, cls in ((state, MachineState), (configuration, MachineConfiguration),
                       (inputs, OperatingInputs), (environment, Environment)):
        if not isinstance(value, cls):
            raise TypeError(f"expected {cls.__name__}")
    nonnegative("delta_time", delta_time)
    c = configuration
    ratio = (c.cooling_conductance / c.thermal_capacity) * delta_time
    nonnegative("cooling ratio", ratio)
    if ratio > 1:
        raise ValueError("unsupported time step: cooling ratio must be <= 1")
    rpm = update_rotational_speed(state.actual_rpm, inputs.commanded_rpm,
                                  delta_time, c.speed_time_constant)
    active = inputs.cutting and inputs.load > 0 and rpm > 0
    torque = calculate_running_torque(c.baseline_torque, c.torque_coefficient,
                                     inputs.load if active else 0) if rpm > 0 else 0.0
    power = calculate_mechanical_power(torque, rpm)
    generated = calculate_heat_generation(power, c.heat_fraction)
    removed = calculate_heat_transfer(c.cooling_conductance, state.process_temperature,
                                     environment.ambient_temperature)
    temperature = update_temperature(state.process_temperature, generated, removed,
                                     c.thermal_capacity, delta_time)
    usage = accumulate_usage(state.tool_usage_minutes, 1 / 60 if active else 0, delta_time)
    return StepResult(MachineState(rpm, temperature, usage), torque, power, generated, removed)
