"""Baseline plan validation and immutable repeated-trial manifests."""

from hashlib import sha256
import json
from math import ceil
import logging
from pathlib import Path
import subprocess
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, TypeAdapter, field_validator, model_validator

from backend.schemas import Identifier
from .baseline_demo import reference_scenarios
from .specification import ExperimentManifest, ExperimentSpec, FrozenSpec, Revision

MAX_TRIALS = 12
MAX_ACTIVE = 8
MAX_MACHINES = 4
MAX_STEPS = 2000
MAX_HORIZON = 3600
MAX_WORK = 30000

Arm = Literal["baseline", "weighted_random_forest", "weighted_xgboost"]
SeedText = Annotated[str, StringConstraints(pattern=r"^(?:0|[1-9][0-9]{0,19})$")]
Status = Literal["created", "queued", "running", "completed", "cancelled", "failed"]
Stopping = Literal["horizon", "first_failure"]


class RecoveryPolicy(FrozenSpec):
    kind: Literal["REPLACE_TOOL", "REPAIR_COOLING", "REPAIR_MECHANICAL", "GENERAL_RECOVERY"]
    duration_seconds: float = Field(ge=.1, le=3600)
    restart: bool = False


class ExperimentRequest(FrozenSpec):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=96)]
    arm: Arm = "baseline"
    configuration: ExperimentSpec
    trial_count: int = Field(default=1, ge=1, le=MAX_TRIALS)
    base_seed: SeedText | None = None
    seeds: Annotated[tuple[SeedText, ...], Field(strict=False, max_length=MAX_TRIALS)] | None = None
    stopping: Stopping = "horizon"
    recovery: RecoveryPolicy | None = None

    @field_validator("configuration", mode="before")
    @classmethod
    def parse_http_specification(cls, value):
        if isinstance(value, dict):
            # FastAPI supplies a parsed object. F11-A validates nested dataclasses in JSON mode.
            return ExperimentSpec.model_validate_json(json.dumps(value))
        return value

    @model_validator(mode="after")
    def check_seeds(self):
        if self.seeds is not None:
            if self.base_seed is not None or len(self.seeds) != self.trial_count:
                raise ValueError("Supply either one base seed or an exact list of trial seeds")
            if len(set(self.seeds)) != len(self.seeds):
                raise ValueError("Trial seeds must be distinct within a batch")
        if any(int(value) >= 2**64 for value in (self.seeds or (self.base_seed or "0",))):
            raise ValueError("Seeds must fit an unsigned 64-bit integer")
        return self


class TrialPlan(FrozenSpec):
    version: Literal["f11b-v1"] = "f11b-v1"
    manifest: ExperimentManifest
    seed: SeedText
    arm: Arm
    seed_strategy: Literal["explicit", "sha256-index-v1"]
    base_seed: SeedText | None
    stopping: Stopping
    recovery: RecoveryPolicy | None
    pairing_key: str
    source_dirty: bool | None


def source_identity(configured: str | None) -> tuple[str | None, bool | None]:
    """Pin the revision once per worker startup. Packaged installs supply it explicitly."""
    if configured:
        return TypeAdapter(Revision).validate_python(configured), None
    root = Path(__file__).resolve().parents[2]
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True, timeout=2, stderr=subprocess.DEVNULL,
        ).strip()
        status = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, text=True, timeout=2, stderr=subprocess.DEVNULL,
        ).strip()
        return TypeAdapter(Revision).validate_python(revision), bool(status)
    except (OSError, subprocess.SubprocessError, ValueError):
        logging.getLogger(__name__).warning("Experiment source revision unavailable")
        return None, None


def presets(revision: str):
    return list(reference_scenarios(revision))


def _digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _derive_trial_seed(base: str, index: int) -> str:
    return str(int(_digest(["sentinel-trial-seeds/v1", base, index])[:16], 16))


def make_plans(request: ExperimentRequest, revision: str, dirty: bool | None) -> tuple[TrialPlan, ...]:
    spec = request.configuration
    if request.arm != "baseline":
        raise ValueError("Only the baseline arm is available. Weighted model arms require F11-C.")
    if spec.source_revision != revision:
        raise ValueError("Configuration source revision differs from the current experiment worker")
    if spec.model_identity or spec.controller_identity:
        raise ValueError("Baseline execution has no model or controller identity")
    if len(spec.machines) > MAX_MACHINES or spec.step_count > MAX_STEPS or spec.horizon_seconds > MAX_HORIZON:
        raise ValueError(f"Limits are {MAX_MACHINES} machines, {MAX_STEPS} steps and {MAX_HORIZON} simulated seconds")
    if len(spec.faults) > 24 or len(spec.demand_profile) > 64:
        raise ValueError("Limits are 24 scheduled faults and 64 demand changes")
    work = 0
    for machine in spec.machines:
        interval = min(machine.fault_parameters.assessment_interval_seconds, machine.process.duration_seconds)
        if interval < .1:
            raise ValueError("Process and assessment periods must be at least 0.1 seconds")
        work += spec.step_count + ceil(spec.horizon_seconds / interval)
    if work * request.trial_count > MAX_WORK:
        raise ValueError(f"Batch exceeds the work limit of {MAX_WORK} estimated plant substeps")

    base = request.base_seed or str(spec.seed)
    seeds = request.seeds or tuple(_derive_trial_seed(base, index) for index in range(request.trial_count))
    plans = []
    for seed in seeds:
        data = json.loads(spec.canonical_json())
        data["seed"] = int(seed)
        canonical = ExperimentSpec.model_validate_json(json.dumps(data))
        manifest = canonical.manifest()
        # A future policy may supply model/controller identities without changing the plant pairing key.
        data.pop("model_identity")
        data.pop("controller_identity")
        key = _digest([data, request.stopping, request.recovery.model_dump(mode="json") if request.recovery else None])
        plans.append(TrialPlan(
            manifest=manifest, seed=seed, arm=request.arm, stopping=request.stopping, recovery=request.recovery,
            seed_strategy="explicit" if request.seeds else "sha256-index-v1",
            base_seed=None if request.seeds else base, pairing_key=key, source_dirty=dirty,
        ))
    return tuple(plans)
