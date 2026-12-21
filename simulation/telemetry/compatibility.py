"""Observed AI4I marginal bounds from reports/ai4i_inspection.json."""
from dataclasses import dataclass
from enum import Enum
from pydantic import ValidationError

from .schemas import TelemetryFeatures


OBSERVED_RANGES = {
    "air_temperature": (295.3, 304.5),
    "process_temperature": (305.7, 313.8),
    "rotational_speed": (1168.0, 2886.0),
    "torque": (3.8, 76.6),
    "tool_wear": (0.0, 253.0),
}


class CompatibilityStatus(str, Enum):
    PHYSICALLY_INVALID = "PHYSICALLY_INVALID"
    OUTSIDE_OBSERVED_RANGE = "OUTSIDE_OBSERVED_RANGE"
    WITHIN_OBSERVED_RANGES = "WITHIN_OBSERVED_RANGES"


@dataclass(frozen=True)
class CompatibilityAssessment:
    status: CompatibilityStatus
    warnings: tuple[str, ...]


def assess_compatibility(features: TelemetryFeatures | dict) -> CompatibilityAssessment:
    """Classify physical validity and observed marginal range membership."""
    try:
        features = TelemetryFeatures.model_validate(features)
    except ValidationError as error:
        return CompatibilityAssessment(CompatibilityStatus.PHYSICALLY_INVALID, (str(error),))
    warnings = tuple(
        f"{name}={getattr(features, name)} outside observed [{low}, {high}]"
        for name, (low, high) in OBSERVED_RANGES.items()
        if not low <= getattr(features, name) <= high
    )
    return CompatibilityAssessment(
        CompatibilityStatus.OUTSIDE_OBSERVED_RANGE if warnings
        else CompatibilityStatus.WITHIN_OBSERVED_RANGES, warnings
    )
