"""Immutable specifications for independently constructed baseline trials."""

from fractions import Fraction
from hashlib import sha256
import json
import platform
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator

from backend.schemas import Identifier
from simulation.faults.definitions import FaultParameters, FaultSpec, ProcessParameters
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import Environment, MachineState

Rule = Literal["HDF", "PWF", "OSF", "TWF", "RNF"]
Revision = Annotated[str, StringConstraints(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]
Identity = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Nonnegative = Annotated[float, Field(ge=0)]
_FAULT_ID = TypeAdapter(Identifier)


class FrozenSpec(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)


class MachineSpec(FrozenSpec):
    machine_id: Identifier
    product_type: Literal["L", "M", "H"]
    physical: MachineConfiguration
    environment: Environment
    initial_state: MachineState
    initial_load: Annotated[float, Field(ge=0, le=1)]
    commanded_rpm: Nonnegative
    initial_dataset_wear: Nonnegative = 0.0
    start_running: bool = False
    stopping_tolerance_rpm: float = Field(default=1.0, gt=0)
    process: ProcessParameters
    fault_parameters: FaultParameters = Field(default_factory=FaultParameters)
    enabled_rules: tuple[Rule, ...] = ()

    @model_validator(mode="after")
    def machine_conditions(self):
        if len(set(self.enabled_rules)) != len(self.enabled_rules):
            raise ValueError("Duplicate failure rule")
        if not self.start_running and self.initial_state.actual_rpm != 0:
            raise ValueError("Offline initialization requires zero actual RPM")
        if self.start_running and self.commanded_rpm == 0:
            raise ValueError("Running initialization requires positive commanded RPM")
        return self


class DemandChange(FrozenSpec):
    """Requested load at the start of a fixed experiment step."""

    machine_id: Identifier
    time_seconds: Nonnegative
    load: Annotated[float, Field(ge=0, le=1)]


class ExperimentSpec(FrozenSpec):
    version: Literal["f11a-v1"] = "f11a-v1"
    scenario_id: Identifier
    source_revision: Revision
    seed: int = Field(ge=0, le=2**64 - 1)
    rng_strategy: Literal["split-v1"] = "split-v1"
    timestep_seconds: float = Field(ge=.01, le=400)
    horizon_seconds: float = Field(gt=0)
    inference_interval_seconds: float | None = Field(default=None, ge=.01, le=3600)
    repair_policy: Literal["none"] = "none"
    restart_policy: Literal["none"] = "none"
    model_identity: Identity | None = None
    controller_identity: Identity | None = None
    machines: tuple[MachineSpec, ...] = Field(min_length=1, max_length=20)
    faults: tuple[FaultSpec, ...] = ()
    demand_profile: tuple[DemandChange, ...] = ()

    @property
    def step_count(self) -> int:
        return int(Fraction(str(self.horizon_seconds)) / Fraction(str(self.timestep_seconds)))

    @model_validator(mode="after")
    def validate_scenario(self):
        machine_ids = {machine.machine_id for machine in self.machines}
        if len(machine_ids) != len(self.machines):
            raise ValueError("Duplicate machine identity")
        timestep = Fraction(str(self.timestep_seconds))
        steps = Fraction(str(self.horizon_seconds)) / timestep
        if steps.denominator != 1 or steps > 2**32:
            raise ValueError("Horizon must contain an integral number of steps, at most 2**32")
        for machine in self.machines:
            if (machine.physical.cooling_conductance / machine.physical.thermal_capacity
                    * self.timestep_seconds > 1):
                raise ValueError(f"Unstable cooling timestep for {machine.machine_id}")
        faults = set()
        for fault in self.faults:
            _FAULT_ID.validate_python(fault.fault_id)
            if fault.machine_id not in machine_ids or fault.injection_time >= self.horizon_seconds:
                raise ValueError("Fault must target a configured machine before the horizon")
            key = fault.machine_id, fault.fault_id
            if key in faults:
                raise ValueError("Duplicate fault identity on the same machine")
            faults.add(key)
        demands = set()
        for demand in self.demand_profile:
            if demand.machine_id not in machine_ids or demand.time_seconds >= self.horizon_seconds:
                raise ValueError("Demand change must target a configured machine before the horizon")
            tick = Fraction(str(demand.time_seconds)) / timestep
            if tick.denominator != 1:
                raise ValueError("Demand change must fall on a timestep boundary")
            key = demand.machine_id, int(tick)
            if key in demands:
                raise ValueError("Conflicting demand changes for the same machine and time")
            demands.add(key)
        return self

    def canonical_json(self) -> str:
        # Strict JSON validation normalizes the float fields of supplied dataclasses.
        normalized = ExperimentSpec.model_validate_json(self.model_dump_json())
        return json.dumps(
            _canonical_values(normalized.model_dump(mode="json")), sort_keys=True,
            separators=(",", ":"), ensure_ascii=True, allow_nan=False,
        )

    def manifest(self) -> "ExperimentManifest":
        canonical = self.canonical_json()
        return ExperimentManifest(
            specification=ExperimentSpec.model_validate_json(canonical),
            configuration_digest=sha256(canonical.encode("ascii")).hexdigest(),
            python_runtime=f"{platform.python_implementation()} {platform.python_version()}",
        )


def _canonical_values(data):
    for machine in data["machines"]:
        machine["enabled_rules"].sort()
    data["machines"].sort(key=lambda machine: machine["machine_id"])
    data["faults"].sort(key=lambda fault: (fault["machine_id"], fault["injection_time"], fault["fault_id"]))
    data["demand_profile"].sort(key=lambda demand: (demand["time_seconds"], demand["machine_id"]))
    return _normalize_zero(data)


def _normalize_zero(value):
    if isinstance(value, dict):
        return {key: _normalize_zero(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_zero(item) for item in value]
    return 0.0 if isinstance(value, float) and value == 0 else value


class ExperimentManifest(FrozenSpec):
    specification: ExperimentSpec
    configuration_digest: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    python_runtime: Identity

    @model_validator(mode="after")
    def verify_digest(self):
        canonical = self.specification.canonical_json()
        if sha256(canonical.encode("ascii")).hexdigest() != self.configuration_digest:
            raise ValueError("Configuration digest does not match the specification")
        return self
