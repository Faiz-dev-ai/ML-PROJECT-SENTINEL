"""Run the baseline catalogue and replay each batch using durable temporary storage."""

from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import json

from .plans import ExperimentRequest, presets
from .runner import ExperimentRunner


def completed(runner, experiment_id):
    deadline = monotonic() + 20
    while monotonic() < deadline:
        result = runner.store.get(experiment_id)
        if result["status"] == "completed":
            return result["trials"]
        if result["status"] in ("failed", "cancelled"):
            raise RuntimeError(result["error"] or result["status"])
        sleep(.02)
    raise TimeoutError("Baseline batch exceeded local verification deadline")


def execute(runner, specification, seeds):
    request = ExperimentRequest(
        name=specification.scenario_id, configuration=specification,
        trial_count=len(seeds), seeds=seeds,
    )
    batch = runner.create(request)
    runner.start(batch["id"])
    return batch["id"], completed(runner, batch["id"])


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--source-revision", help="Source revision override for packaged builds")
    args = cli.parse_args()
    with TemporaryDirectory(prefix="sentinel-baseline-") as directory:
        runner = ExperimentRunner(str(Path(directory, "experiments.sqlite3")), args.source_revision)
        try:
            if runner.revision is None:
                raise RuntimeError("Supply the experiment source revision")
            for scenario in presets(runner.revision):
                seeds = {"twf": ("0", "1"), "rnf": ("62", "63")}.get(scenario.scenario_id, ("7", "8"))
                identifier, initial = execute(runner, scenario, seeds)
                _, replay = execute(runner, scenario, seeds)
                results = []
                for first, second in zip(initial, replay, strict=True):
                    for field in ("configuration_digest", "trace_digest", "metrics"):
                        assert first[field] == second[field], (scenario.scenario_id, field)
                    final_events = runner.store.events(identifier, first["id"], 0, 200)["items"]
                    snapshot = next(row["data"] for row in final_events if row["kind"] == "FINAL_OBSERVATION")
                    metrics = first["metrics"]
                    results.append({
                        "seed": first["seed"], "failures": metrics["causes"], "cycles": metrics["completed_cycles"],
                        "first_failure": metrics["first_failure"], "first_eligible_s": metrics["first_eligible_sample_seconds"],
                        "downtime_s": metrics["downtime_seconds"], "final": snapshot,
                    })
                print(json.dumps({"scenario": scenario.scenario_id, "replayed": True, "trials": results}))
        finally:
            runner.close()


if __name__ == "__main__":
    main()
