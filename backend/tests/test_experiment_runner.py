"""Independent event ledger expectations and production API/worker regressions."""

import json
from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient
import pytest

from backend.config import Settings
from backend.experiments.metrics import distribution, summarize_batch, summarize_trial
from backend.experiments.plans import ExperimentRequest, make_plans, presets
from backend.experiments.store import ExperimentStore, event
from backend.experiments.trial import ExperimentTrial
from backend.main import create_app

PREFIX = "/api/v1/experiments"
REV = "35f47656cf47922a8c0a1728c43b31a218e1acd8"
TERMINAL = {"completed", "failed", "cancelled"}


def body(scenario="pwf-startup", **changes):
    selected = next(item for item in presets(REV) if item.scenario_id == scenario)
    return {
        "name": f"Verification {scenario}", "configuration": selected.model_dump(mode="json"),
        "trial_count": 2, "seeds": ["7", "8"],
    } | changes


def await_state(client, identifier, states=TERMINAL):
    deadline = monotonic() + 8
    while monotonic() < deadline:
        row = client.get(f"{PREFIX}/{identifier}").raise_for_status().json()
        if row["status"] in states:
            return row
        sleep(.01)
    pytest.fail(f"Experiment never entered {states}: {row['status']}")


def launch(client, specification):
    saved = client.post(PREFIX, json=specification)
    assert saved.status_code == 201, saved.text
    identifier = saved.json()["id"]
    assert client.post(f"{PREFIX}/{identifier}/start").status_code == 202
    return identifier


def events(client, experiment_id, row, limit=200):
    path = f"{PREFIX}/{experiment_id}/trials/{row['id']}/events"
    out, after = [], 0
    while after is not None:
        page = client.get(path, params={"after": after, "limit": limit}).raise_for_status().json()
        out.extend(page["items"])
        after = page["next_after"]
    return out


@pytest.fixture
def client():
    with TestClient(create_app(Settings(experiment_source_revision=REV))) as instance:
        yield instance


def test_actual_repeated_run_isolated_with_ordered_events_and_manifest(client):
    factory = client.get("/api/v1/simulation").json()
    generation = client.get("/api/v1/scheduler").json()["generation"]
    first = launch(client, body())
    original = await_state(client, first)
    second = launch(client, body())
    replay = await_state(client, second)
    assert original["status"] == replay["status"] == "completed"
    assert original["trials"][0]["generation"] != original["trials"][1]["generation"]
    for earlier, later in zip(original["trials"], replay["trials"]):
        assert earlier["metrics"] == later["metrics"]
        assert earlier["trace_digest"] == later["trace_digest"] and len(earlier["trace_digest"]) == 64
        result = earlier["metrics"]
        assert result["causes"] == {"PWF": 1}
        assert result["first_failure"] == {"seconds": 1, "event_observed": True}
        assert result["downtime_seconds"] == 11
        assert result["first_eligible_sample_seconds"] is None
        assert result["productive_seconds"] == 1
        assert result["availability"] == pytest.approx(1 / 12)
        assert result["estimated_cost"] is None and result["intervention_effectiveness"] is None
        rows = events(client, first, earlier, limit=3)
        other = events(client, second, later)
        assert [r["seq"] for r in rows] == list(range(1, len(rows) + 1))
        assert len({row["event_id"] for row in rows}) == len(rows)
        assert [r["simulation_time"] for r in rows] == sorted(r["simulation_time"] for r in rows)
        compare = lambda row: (row["simulation_time"], row["kind"], row["machine_id"], row["data"])
        assert list(map(compare, rows)) == list(map(compare, other))
        detail = client.get(f"{PREFIX}/{first}/trials/{earlier['id']}").json()
        assert detail["plan"]["manifest"]["configuration_digest"] == earlier["configuration_digest"]
        assert detail["plan"]["manifest"]["specification"]["seed"] == int(earlier["seed"])
        assert detail["pairing_key"] == later["pairing_key"]
    assert client.get("/api/v1/simulation").json() == factory
    assert client.get("/api/v1/scheduler").json()["generation"] == generation
    assert client.get("/api/v1/history/event").json()["items"] == []
    assert client.get(f"{PREFIX}/{first}/trials/{replay['trials'][0]['id']}").status_code == 404


def test_real_maintenance_and_recovery_milestones(client):
    # Crossing OSF at 2 s leaves nonzero RPM. At the first stationary boundary,
    # replacing the worn tool clears OSF and resets wear. The next cycle proves recovery.
    specification = body("osf", trial_count=1, seeds=["7"], recovery={
        "kind": "REPLACE_TOOL", "duration_seconds": 2.5, "restart": True,
    })
    specification["configuration"]["horizon_seconds"] = 30
    identifier = launch(client, specification)
    trial = await_state(client, identifier)["trials"][0]
    assert trial["status"] == "completed"
    metrics = trial["metrics"]
    bay = metrics["machines"]["bay"]
    failure = bay["failures"][0]
    assert failure["at"] == 2
    # 1500*exp(-15/2) falls below 1 RPM first at t=17.
    assert failure["maintenance_started_at"] == 17
    assert failure["maintenance_completed_at"] == 19.5
    assert failure["running_at"] == 20
    assert failure["first_cycle_at"] == 22
    assert bay["unplanned_downtime_seconds"] == 15
    assert bay["planned_downtime_seconds"] == 2.5
    assert bay["tool_replacements"] == 1
    assert bay["completed_cycles"] == 6


def test_exact_metric_fixture_counts_one_episode_per_transition_and_censors():
    stream = [
        event("LIFECYCLE", 0, "one", {"details": "RUNNING"}), event("PRODUCTIVE_START", 0, "one"),
        event("PROCESS_COMPLETED", 2, "one"), event("PRODUCTIVE_END", 3, "one"),
        event("LIFECYCLE", 3, "one", {"details": "FAILED"}),
        event("FAILURE", 3, "one", {"conditions": ["PWF", "OSF"]}),
        event("FAILURE_CONDITION", 4, "one", {"conditions": ["PWF", "OSF", "PHYSICAL_OVERHEAT"]}),
        event("LIFECYCLE", 5, "one", {"details": "MAINTENANCE"}),
        event("MAINTENANCE_STARTED", 5, "one", {"details": "REPLACE_TOOL", "planned_duration_seconds": 8}),
    ]
    metrics = summarize_trial(["one", "idle"], stream, 9, "completed")
    assert metrics["failure_count"] == 1
    assert metrics["causes"] == {"PWF": 1, "OSF": 1, "PHYSICAL_OVERHEAT": 1}
    assert (metrics["productive_seconds"], metrics["unplanned_downtime_seconds"], metrics["planned_downtime_seconds"]) == (3, 2, 4)
    assert metrics["availability"] == pytest.approx(3 / 9)
    assert metrics["completed_cycles"] == 1
    machine = metrics["machines"]["one"]
    assert machine["maintenance"][0]["actual_seconds"] == 4
    assert machine["maintenance"][0]["status"] == "unresolved"
    assert machine["failures"][0]["first_cycle_at"] is None
    assert machine["failures"][0]["censored_at"] == 9
    assert metrics["machines"]["idle"]["availability"] is None
    assert metrics["machines"]["idle"]["failure_observation"] == {"seconds": 9, "event_observed": False}
    assert summarize_trial(["one"], stream, 9, "cancelled")["machines"]["one"]["maintenance"][0]["status"] == "interrupted"


def test_simultaneous_conditions_from_the_real_plant(client):
    config = body("hdf")
    bay = config["configuration"]["machines"][0]
    bay["enabled_rules"] = ["HDF", "OSF"]
    bay["initial_dataset_wear"] = 350
    identifier = launch(client, config)
    done = await_state(client, identifier)
    assert done["trials"][0]["metrics"]["causes"] == {"HDF": 1, "OSF": 1}
    assert done["trials"][0]["metrics"]["failure_count"] == 1


def test_cancellation_after_committed_step_preserves_partial_metrics(client, monkeypatch):
    pending = Event()
    release = Event()
    original = ExperimentTrial.advance
    calls = 0

    def hold_second_step(self):
        nonlocal calls
        calls += 1
        if calls == 2:
            pending.set()
            assert release.wait(5)
        return original(self)

    monkeypatch.setattr(ExperimentTrial, "advance", hold_second_step)
    identifier = launch(client, body("normal"))
    try:
        assert pending.wait(5)
        running = client.get(f"{PREFIX}/{identifier}").json()
        assert running["trials"][0]["steps_done"] == 1
        assert client.post(f"{PREFIX}/{identifier}/cancel").status_code == 202
    finally:
        release.set()
    done = await_state(client, identifier)
    assert done["status"] == "cancelled"
    started, skipped = done["trials"]
    assert started["steps_done"] == 2 and started["metrics"]["completed_cycles"] == 1
    assert skipped["steps_done"] == 0 and skipped["metrics"] is None
    assert events(client, identifier, started)[-1]["kind"] == "TRIAL_CANCELLED"
    assert client.get(f"{PREFIX}/{identifier}/summary").json()["completed_cycles"] is None


def test_durable_restart_recovers_completed_and_marks_interrupted_once(tmp_path):
    path = str(tmp_path / "experiments.sqlite3")
    settings = Settings(experiment_database=path, experiment_source_revision=REV)
    with TestClient(create_app(settings)) as first:
        completed = launch(first, body("normal"))
        assert await_state(first, completed)["status"] == "completed"

    # Construct a database left by an interrupted process without racing a real worker.
    store = ExperimentStore(path)
    try:
        req = ExperimentRequest.model_validate_json(json.dumps(body("normal")))
        record = store.create("Interrupted", "normal", make_plans(req, REV, False))
        identifier = record["id"]
        store.queue(identifier)
        assert store.claim() == identifier
        trial = record["trials"][0]["id"]
        store.begin_trial(identifier, trial, "checkpoint", [event("TRIAL_STARTED", 0)])
        store.record_step(identifier, trial, 1, 1, [event("LIFECYCLE", 0, "bay", {"details": "RUNNING"})])
        with pytest.raises(RuntimeError, match="Invalid trial progress"):
            store.record_step(identifier, trial, 1, 1, [event("TRIAL_STARTED", 0)])
    finally:
        store.close()
    with TestClient(create_app(settings)) as later:
        assert later.get(f"{PREFIX}/{completed}").json()["status"] == "completed"
        recovered = later.get(f"{PREFIX}/{identifier}").json()
        assert recovered["status"] == "failed"
        assert recovered["trials"][0]["steps_done"] == 1
        timeline = events(later, identifier, recovered["trials"][0])
        assert [row["kind"] for row in timeline] == ["TRIAL_STARTED", "LIFECYCLE", "TRIAL_FAILED"]
        assert recovered["trials"][0]["metrics"]["first_failure"]["event_observed"] is False
        page = later.get(PREFIX, params={"limit": 1}).json()
        assert page["items"][0]["id"] == identifier
        assert later.get(PREFIX, params={"before": page["next_before"]}).json()["items"][0]["id"] == completed


def test_plan_validation_seed_limits_and_baseline_only(client):
    catalog = client.get(PREFIX + "/scenarios").json()
    assert [row["available"] for row in catalog["arms"]] == [True, False, False]
    assert client.post(PREFIX, json=body(arm="weighted_xgboost")).status_code == 422
    assert client.post(PREFIX, json=body(seeds=["7", "7"])).status_code == 422
    assert client.post(PREFIX, json=body(trial_count=13)).status_code == 422
    huge = body()
    huge["configuration"]["horizon_seconds"] = 3601
    assert client.post(PREFIX, json=huge).status_code == 422
    huge["configuration"]["horizon_seconds"] = 3600
    huge["configuration"]["timestep_seconds"] = .01
    assert client.post(PREFIX, json=huge).status_code == 422
    explicit = body(seeds=["1", "18446744073709551615"])
    allowed = client.post(PREFIX + "/validate", json=explicit).raise_for_status().json()
    assert allowed["plans"][1]["seed"] == "18446744073709551615"
    assert client.post(PREFIX + "/validate", json=body(seeds=["1", "18446744073709551616"])).status_code == 422
    derived = body(seeds=None, base_seed="42")
    first = client.post(PREFIX + "/validate", json=derived).json()
    second = client.post(PREFIX + "/validate", json=derived).json()
    assert first == second
    assert first["plans"][0]["seed"] != first["plans"][1]["seed"]
    assert first["plans"][0]["pairing_key"] != first["plans"][1]["pairing_key"]
    assert client.get(PREFIX).json()["items"] == []


def test_capacity_and_first_failure_stops_at_a_recorded_endpoint(client):
    for index in range(8):
        assert client.post(PREFIX, json=body(name=f"saved {index}")).status_code == 201
    assert client.post(PREFIX, json=body()).status_code == 409
    created = client.get(PREFIX).json()["items"][0]
    assert client.post(f"{PREFIX}/{created['id']}/cancel").status_code == 202
    identifier = launch(client, body(stopping="first_failure"))
    done = await_state(client, identifier)
    assert all(row["steps_done"] == 1 for row in done["trials"])
    assert events(client, identifier, done["trials"][0])[-1]["data"]["reason"] == "first_failure"


def test_distribution_and_censoring_have_independent_expected_values():
    empty = distribution([])
    assert empty is None
    assert distribution([4])["sample_sd"] is None
    observed = distribution([1, 3, 5, 7])
    assert observed["mean"] == observed["median"] == 4
    assert observed["sample_sd"] == pytest.approx((20 / 3) ** .5)
    assert (observed["q1"], observed["q3"]) == (2.5, 5.5)
    records = [
        {"status": "completed", "metrics": summarize_trial(["bay"], [], 12, "completed")},
        {"status": "cancelled", "metrics": summarize_trial(["bay"], [], 2, "cancelled")},
    ]
    summary = summarize_batch(records, "horizon")
    assert summary["completed"] == 1
    assert summary["censored_first_failure"] == 1
    assert summary["observed_first_failure_seconds"] is None
    assert summary["availability"] is None
    assert summary["confidence_interval"] is None


def test_failed_execution_retains_terminal_error_without_inventing_results(client):
    request = body("normal", trial_count=1, seeds=["7"])
    bay = request["configuration"]["machines"][0]
    bay["initial_state"]["actual_rpm"] = bay["commanded_rpm"] = 1e308
    identifier = launch(client, request)
    done = await_state(client, identifier)
    assert done["status"] == "failed"
    trial = done["trials"][0]
    assert trial["steps_done"] == 0
    assert trial["error"] == "Simulation rejected trial execution"
    assert trial["metrics"]["failure_count"] == 0  # Execution error is not a plant failure.
    assert trial["metrics"]["failure_free_completion"] is None
    assert events(client, identifier, trial)[-1]["kind"] == "TRIAL_FAILED"


def test_failed_event_write_rolls_back_progress_and_can_retry(tmp_path, monkeypatch):
    import sqlite3
    from backend.experiments.store import ExperimentStorageError

    request = ExperimentRequest.model_validate_json(json.dumps(body("normal", trial_count=1, seeds=["7"])))
    store = ExperimentStore(str(tmp_path / "experiments.sqlite3"))
    try:
        run = store.create("Atomic event write", "normal", make_plans(request, REV, False))
        identifier, trial = run["id"], run["trials"][0]["id"]
        store.queue(identifier)
        store.claim()
        store.begin_trial(identifier, trial, "snapshot", [event("TRIAL_STARTED", 0)])
        append = store._append

        def insert_then_fail(*args):
            append(*args)
            raise sqlite3.OperationalError("test write fault")

        with monkeypatch.context() as patch:
            patch.setattr(store, "_append", insert_then_fail)
            with pytest.raises(ExperimentStorageError):
                store.record_step(identifier, trial, 1, 1, [event("PROCESS_COMPLETED", 1, "bay")])
        assert store.trial(identifier, trial)["steps_done"] == 0
        assert len(store.events(identifier, trial, 0, 10)["items"]) == 1
        store.record_step(identifier, trial, 1, 1, [event("PROCESS_COMPLETED", 1, "bay")])
        assert len(store.events(identifier, trial, 0, 10)["items"]) == 2
    finally:
        store.close()


def test_reference_stream_distributions_with_fixed_audit_seed():
    from simulation.faults.failure_rules import FailureRules
    from simulation.faults.random_streams import FaultRandomStreams

    streams = FaultRandomStreams(19775, "audit-distributions", "split-v1")
    reference = FailureRules()
    twf = sum(streams.twf_decision.random() < reference.twf_failure_probability for _ in range(50_000))
    rnf = sum(streams.rnf_cycle.random() < reference.rnf_probability_per_cycle for _ in range(200_000))
    assert .41 < twf / 50_000 < .44
    assert .0007 < rnf / 200_000 < .0013


def test_created_experiment_cannot_run_after_worker_source_changes(tmp_path):
    path = str(tmp_path / "experiment-revision.sqlite3")
    with TestClient(create_app(Settings(experiment_database=path, experiment_source_revision=REV))) as previous:
        identifier = previous.post(PREFIX, json=body("normal")).raise_for_status().json()["id"]

    with TestClient(create_app(Settings(experiment_database=path, experiment_source_revision="b" * 40))) as current:
        response = current.post(f"{PREFIX}/{identifier}/start")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "experiment_revision_mismatch"
        saved = current.get(f"{PREFIX}/{identifier}").raise_for_status().json()
        assert saved["status"] == "created"
        assert all(trial["generation"] is None for trial in saved["trials"])
        assert all(trial["source_revision"] == REV for trial in saved["trials"])
