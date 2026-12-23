"""Verify isolated reference scenarios with the original failure rules."""

from argparse import ArgumentParser
import json

from simulation.faults.definitions import FaultKind, FaultSpec, ProcessParameters
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import Environment, MachineState
from simulation.telemetry.compatibility import CompatibilityStatus

from .specification import DemandChange, ExperimentSpec, MachineSpec
from .trial import open_trial


def reference_machine(**overrides) -> MachineSpec:
    fields = {
        "machine_id": "bay", "product_type": "M",
        "physical": MachineConfiguration(15, 50, 1500, 2, .1, 10000, 25),
        "environment": Environment(298), "initial_state": MachineState(1500, 310, 0),
        "initial_load": .5, "commanded_rpm": 1500, "start_running": True,
        "process": ProcessParameters(2),
    }
    return MachineSpec(**(fields | overrides))


def reference_scenarios(source_revision: str):
    common = {"source_revision": source_revision, "seed": 7, "timestep_seconds": 1.0,
              "horizon_seconds": 12.0, "inference_interval_seconds": 2.0}
    yield ExperimentSpec(**common, scenario_id="normal", machines=(reference_machine(),))
    yield ExperimentSpec(**common, scenario_id="hdf", machines=(reference_machine(
        enabled_rules=("HDF",), initial_state=MachineState(1300, 305, 0), commanded_rpm=1300,
    ),))
    yield ExperimentSpec(**common, scenario_id="pwf-startup", machines=(reference_machine(
        enabled_rules=("PWF",), initial_state=MachineState(0, 310, 0),
    ),))
    yield ExperimentSpec(**common, scenario_id="pwf-steady", machines=(reference_machine(enabled_rules=("PWF",)),))
    yield ExperimentSpec(**common, scenario_id="osf", machines=(reference_machine(
        enabled_rules=("OSF",), initial_dataset_wear=299,
    ),))
    # Seeds selected to exercise both distinct stochastic failure paths in short runs.
    yield ExperimentSpec(**(common | {"seed": 0, "horizon_seconds": 40}), scenario_id="twf",
                         machines=(reference_machine(enabled_rules=("TWF",), initial_dataset_wear=199),))
    yield ExperimentSpec(**(common | {"seed": 62}), scenario_id="rnf",
                         machines=(reference_machine(enabled_rules=("RNF",)),))
    for kind in FaultKind:
        yield ExperimentSpec(**common, scenario_id=kind.value.lower(), machines=(reference_machine(),),
                             faults=(FaultSpec(kind.value.lower(), "bay", kind, .2, 2, .03),))
    yield ExperimentSpec(**common, scenario_id="demand-profile", machines=(reference_machine(),),
                         demand_profile=(DemandChange(machine_id="bay", time_seconds=2, load=.6),
                                         DemandChange(machine_id="bay", time_seconds=4, load=.7)))


def observe(trial):
    trajectory = []
    opportunities = []
    interval = trial.manifest.specification.inference_interval_seconds
    next_opportunity = interval
    for _ in range(trial.manifest.specification.step_count):
        step = trial.advance()
        elapsed = step.observations.simulation_time
        sample = trial.telemetry("bay")
        if next_opportunity is not None and elapsed >= next_opportunity:
            if sample.payload.simulation_time == elapsed and sample.inference.eligible:
                opportunities.append((elapsed, sample.compatibility.status is CompatibilityStatus.WITHIN_OBSERVED_RANGES))
            # This audit samples configured integer boundaries and never calls an ML service.
            next_opportunity += interval
        trajectory.append(trial.diagnostics("bay"))

    snapshot = trajectory[-1]
    failure = next((event for event in snapshot.events if event.event_type == "FAILURE"), None)
    before_failure = [item for item in opportunities if failure is None or item[0] < failure.simulation_time]
    return trajectory, {
        "scenario": trial.manifest.specification.scenario_id,
        "seed": trial.manifest.specification.seed,
        "digest": trial.manifest.configuration_digest,
        "final_rpm": round(snapshot.machine.state.actual_rpm, 3),
        "final_temperature_k": round(snapshot.machine.state.process_temperature, 3),
        "final_torque_nm": round(snapshot.machine.latest.torque, 3),
        "cycles": snapshot.completed_cycles,
        "dataset_wear_minutes": snapshot.dataset_wear_minutes,
        "first_eligible_sample_s": before_failure[0][0] if before_failure else None,
        "in_range_samples_before_failure": sum(in_range for _, in_range in before_failure),
        "failure_s": failure.simulation_time if failure else None,
        "causes": failure.conditions if failure else (),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source-revision", required=True)
    args = parser.parse_args()
    for spec in reference_scenarios(args.source_revision):
        with open_trial(spec) as trial:
            trace, summary = observe(trial)
            trial.reset()
            replay, _ = observe(trial)
        with open_trial(spec) as independent:
            rebuilt, _ = observe(independent)
        assert trace == replay == rebuilt, spec.scenario_id
        print(json.dumps(summary | {"replayed": True}))


if __name__ == "__main__":
    main()
