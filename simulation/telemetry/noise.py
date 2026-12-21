"""Per-machine, per-sensor seeded Gaussian measurement noise."""
from dataclasses import dataclass, fields
import hashlib
import random

from simulation.physics._validation import nonnegative


SENSOR_NAMES = ("air_temperature", "process_temperature", "rotational_speed", "torque")


@dataclass(frozen=True)
class SensorNoiseConfig:
    air_temperature: float = 0.0
    process_temperature: float = 0.0
    rotational_speed: float = 0.0
    torque: float = 0.0

    def __post_init__(self) -> None:
        for field in fields(self):
            nonnegative(field.name, getattr(self, field.name))


class VirtualSensors:
    def __init__(self, config: SensorNoiseConfig | None = None, seed: int = 0) -> None:
        if config is not None and not isinstance(config, SensorNoiseConfig):
            raise TypeError("config must be SensorNoiseConfig")
        if type(seed) is not int:
            raise TypeError("seed must be an integer")
        self.config = config or SensorNoiseConfig()
        self.seed = seed
        self.reset()

    def reset(self) -> None:
        self._streams: dict[tuple[str, str], random.Random] = {}

    def preview(
        self, machine_id: str, values: dict[str, float | str],
    ) -> tuple[dict[str, float | str], dict[tuple[str, str], random.Random]]:
        """Calculate a candidate without advancing any committed RNG state."""
        result = values.copy()
        next_states = {}
        for name in SENSOR_NAMES:
            sigma = getattr(self.config, name)
            if sigma == 0:
                continue
            key = (machine_id, name)
            stream = self._streams.get(key)
            if stream is None:
                digest = hashlib.sha256(f"{self.seed}\0{machine_id}\0{name}".encode()).digest()
                candidate = random.Random(int.from_bytes(digest, "big"))
            else:
                candidate = random.Random(0)
                candidate.setstate(stream.getstate())
            result[name] = float(result[name]) + candidate.gauss(0, sigma)
            next_states[key] = candidate
        return result, next_states

    def commit(self, states: dict[tuple[str, str], random.Random]) -> None:
        self._streams.update(states)
