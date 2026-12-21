"""Explicit classifier eligibility, independent of machine safety logic."""
from dataclasses import dataclass

from simulation.machines.machine import Lifecycle
from .compatibility import CompatibilityAssessment, CompatibilityStatus


@dataclass(frozen=True)
class InferenceEligibility:
    eligible: bool
    reason: str
    warnings: tuple[str, ...]


def assess_inference(
    lifecycle: Lifecycle, requested_load: float, actual_rpm: float,
    measured_rpm: float,
    compatibility: CompatibilityAssessment,
) -> InferenceEligibility:
    if lifecycle is not Lifecycle.RUNNING:
        return InferenceEligibility(False, f"lifecycle is {lifecycle.value}", compatibility.warnings)
    if requested_load <= 0 or actual_rpm <= 0 or measured_rpm <= 0:
        return InferenceEligibility(False, "running but not actively cutting", compatibility.warnings)
    if compatibility.status is CompatibilityStatus.PHYSICALLY_INVALID:
        return InferenceEligibility(False, "physically invalid measurement", compatibility.warnings)
    reason = ("active machining; range warnings require review"
              if compatibility.warnings else "active machining")
    return InferenceEligibility(True, reason, compatibility.warnings)
