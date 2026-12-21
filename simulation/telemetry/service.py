"""Endpoint telemetry sampling from F04's safe process observation."""
from dataclasses import dataclass
import math

from simulation.faults.fault_engine import FaultMachine
from simulation.physics._validation import nonnegative

from .compatibility import CompatibilityAssessment, assess_compatibility
from .eligibility import InferenceEligibility, assess_inference
from .noise import SensorNoiseConfig, VirtualSensors
from .schemas import OperationalSnapshot, TelemetryFeatures, TelemetryMessage


@dataclass(frozen=True)
class TelemetrySample:
    payload: TelemetryMessage
    operational: OperationalSnapshot
    compatibility: CompatibilityAssessment
    inference: InferenceEligibility


class TelemetryService:
    """At most one endpoint sample when a simulation-time interval is due.

    The first observation is due immediately. Skipped intervals never generate
    invented historical values. A failed sample advances neither schedule nor
    sensor RNG. Call reset with the simulation reset to replay from time zero.
    """

    def __init__(self, interval_seconds: float = 1.0,
                 noise: SensorNoiseConfig | None = None, seed: int = 0) -> None:
        nonnegative("interval_seconds", interval_seconds)
        if interval_seconds == 0:
            raise ValueError("interval_seconds must be positive")
        self.interval_seconds = interval_seconds
        self.sensors = VirtualSensors(noise, seed)
        self._last_sample: dict[str, tuple[float, int]] = {}

    def reset(self) -> None:
        self._last_sample.clear()
        self.sensors.reset()

    def sample(self, machine: FaultMachine, simulation_time: float) -> TelemetrySample | None:
        if not isinstance(machine, FaultMachine):
            raise TypeError("dataset-compatible telemetry requires FaultMachine")
        nonnegative("simulation_time", simulation_time)
        machine_id = machine.machine_id
        quotient = simulation_time / self.interval_seconds
        if not math.isfinite(quotient):
            raise ValueError("simulation time and sampling interval exceed grid precision")
        # Tolerate one ULP of rounding at a boundary, e.g. 0.3 / 0.1.
        slot = math.floor(math.nextafter(quotient, math.inf) if quotient < 2**52 else quotient)
        previous = self._last_sample.get(machine_id)
        if previous is not None:
            last_time, last_slot = previous
            if simulation_time < last_time:
                raise ValueError("simulation time reversed; reset telemetry with the simulation")
            if simulation_time == last_time or slot <= last_slot:
                return None
        observation = machine.get_process_observation()
        if simulation_time != observation.simulation_time:
            raise ValueError("sample time must match the machine observation time")
        snapshot = observation.machine
        latest = snapshot.latest
        values = {
            "air_temperature": snapshot.environment.ambient_temperature,
            "process_temperature": snapshot.state.process_temperature,
            "rotational_speed": snapshot.state.actual_rpm,
            "torque": latest.torque if latest is not None else 0.0,
            "tool_wear": observation.dataset_wear_minutes,
            "product_type": observation.product_type,
        }
        noisy, states = self.sensors.preview(machine_id, values)
        # Reject a negative/non-finite noisy value; never clamp to physical or
        # statistical bounds. A retry sees the same draw until configuration or
        # underlying measurements change.
        features = TelemetryFeatures.model_validate(noisy)
        payload = TelemetryMessage(
            schema_version="1.0.0", machine_id=machine_id,
            simulation_time=simulation_time, features=features,
        )
        operational = OperationalSnapshot(
            machine_id=machine_id, simulation_time=simulation_time,
            lifecycle=snapshot.lifecycle.value,
            active_cutting_minutes=snapshot.state.tool_usage_minutes,
            completed_process_cycles=observation.completed_cycles,
            requested_load=snapshot.requested_load,
            commanded_rpm=snapshot.commanded_rpm,
            mechanical_power_w=latest.mechanical_power if latest is not None else 0.0,
            dataset_wear_minutes=observation.dataset_wear_minutes,
        )
        compatibility = assess_compatibility(features)
        inference = assess_inference(
            snapshot.lifecycle, snapshot.requested_load,
            snapshot.state.actual_rpm, features.rotational_speed, compatibility,
        )
        self.sensors.commit(states)
        self._last_sample[machine_id] = (simulation_time, slot)
        return TelemetrySample(payload, operational, compatibility, inference)
