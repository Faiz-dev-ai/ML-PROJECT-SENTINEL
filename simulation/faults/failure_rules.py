"""Configurable AI4I synthetic failure rules, never industrial safety limits."""
from dataclasses import dataclass, fields

from simulation.physics._validation import nonnegative


@dataclass(frozen=True)
class FailureRules:
    """TWF threshold minutes, RNF chance per completed eligible process."""
    hdf_delta_k: float = 8.6
    hdf_rpm: float = 1380.0
    pwf_min_w: float = 3500.0
    pwf_max_w: float = 9000.0
    osf_l: float = 11000.0
    osf_m: float = 12000.0
    osf_h: float = 13000.0
    twf_min_minutes: float = 200.0
    twf_max_minutes: float = 240.0
    twf_failure_probability: float = 51 / 120
    rnf_probability_per_cycle: float = 0.001
    enabled: frozenset[str] = frozenset({"HDF", "PWF", "OSF", "TWF", "RNF"})

    def __post_init__(self) -> None:
        for field in fields(self):
            if field.name != "enabled":
                nonnegative(field.name, getattr(self, field.name))
        if self.pwf_min_w >= self.pwf_max_w:
            raise ValueError("power bounds must increase")
        if self.twf_min_minutes > self.twf_max_minutes:
            raise ValueError("TWF threshold bounds must increase")
        if self.twf_failure_probability > 1 or self.rnf_probability_per_cycle > 1:
            raise ValueError("probabilities must be <= 1")
        if not isinstance(self.enabled, frozenset) or not self.enabled <= {
            "HDF", "PWF", "OSF", "TWF", "RNF"
        }:
            raise ValueError("enabled must be a frozenset of known rule names")


def assess_deterministic(
    rules: FailureRules, *, active: bool, temperature_k: float,
    ambient_k: float, rpm: float, power_w: float, torque_nm: float,
    wear_minutes: float, product_type: str,
) -> tuple[str, ...]:
    """Return simultaneous HDF/PWF/OSF flags only for active machining."""
    if not active:
        return ()
    for name, value in (
        ("temperature_k", temperature_k), ("ambient_k", ambient_k),
        ("rpm", rpm), ("power_w", power_w), ("torque_nm", torque_nm),
        ("wear_minutes", wear_minutes),
    ):
        nonnegative(name, value)
    if product_type not in ("L", "M", "H"):
        raise ValueError("product_type must be L, M or H")
    found = []
    if "HDF" in rules.enabled and temperature_k - ambient_k < rules.hdf_delta_k and rpm < rules.hdf_rpm:
        found.append("HDF")
    if "PWF" in rules.enabled and (power_w < rules.pwf_min_w or power_w > rules.pwf_max_w):
        found.append("PWF")
    threshold = {"L": rules.osf_l, "M": rules.osf_m, "H": rules.osf_h}[product_type]
    if "OSF" in rules.enabled and wear_minutes * torque_nm > threshold:
        found.append("OSF")
    return tuple(found)
