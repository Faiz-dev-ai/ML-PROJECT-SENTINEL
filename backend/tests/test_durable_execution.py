"""F07-B isolated simulator and receipt transports. No ML service or V2 routes."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from threading import Event
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from backend.config import IntelligenceSettings, Settings
from backend.intelligence.durable_execution import DurableExecution
from backend.intelligence.outbox import ReceiptDeliveryConflict, ReceiptOutbox
from backend.intelligence.receipts import ExecutionReceipt, ReceiptAcknowledgement
from backend.intelligence.schemas import ControlledShutdown, Correlation, InferenceRequest, Prediction, ReduceLoad
from backend.main import create_app
from backend.realtime.history import HistoryError, HistoryStore, _SCHEMA
from backend.realtime.playback import Playback
from backend.realtime.receipt_ledger import ReceiptConflict, canonical_bytes
from backend.schemas import ControlsRequest, MaintenanceRequest, StepRequest
from backend.services.simulation import ServiceError, SimulationService


M = "machine_001"
OTHER = "machine_002"


@contextmanager
def isolated(path, *, autonomous=True):
    history = HistoryStore(str(path))
    settings = Settings(intelligence=IntelligenceSettings(allow_autonomous=autonomous), scheduled_inference=True)
    simulation = SimulationService(settings, history)
    try:
        yield simulation, history, DurableExecution(simulation)
    finally:
        simulation.close()
        history.close()


@pytest.fixture
def plant(tmp_path):
    with isolated(tmp_path / "history.sqlite3") as (sim, history, execution):
        sim.execute("start", M)
        sim.execute("start", OTHER)
        sim.execute("step", request=StepRequest(seconds=4))
        yield sim, history, execution, execution.open_session(sim.generation)


def proposal(sim, session, *, machine=M, command_id="reduce", **overrides):
    snapshot = sim.inference_snapshot(machine, controller_session_id=session)
    context = snapshot.context
    correlation = Correlation(request_id="req_" + command_id, **context.model_dump(include={
        "machine_id", "sample_id", "generation", "simulation_time", "state_revision",
    }))
    fields = {"issued_at": context.simulation_time, "expires_at": context.simulation_time + 1,
              "parameters": {"target_load": .3}} | overrides
    command = ReduceLoad(command="REDUCE_LOAD", command_id=command_id, **fields)
    return snapshot, correlation, command


def allow():
    return True


class IsolatedReceiptReceiver:
    """Fixture-only receiver with byte-for-byte idempotency and controllable lost acks."""

    def __init__(self, *, lose_ack=False):
        self.accepted = {}
        self.attempts = []
        self.lose_ack = lose_ack

    def send(self, payload):
        self.attempts.append(payload)
        receipt_id = ExecutionReceipt.model_validate_json(payload).receipt_id
        previous = self.accepted.get(receipt_id)
        if previous is not None and previous != payload:
            raise ReceiptDeliveryConflict
        self.accepted[receipt_id] = payload
        if self.lose_ack:
            self.lose_ack = False
            raise TimeoutError("fixture acknowledgement lost")
        return ReceiptAcknowledgement(receipt_id=receipt_id, disposition="duplicate" if previous else "accepted")


def test_snapshot_binds_context_to_same_sample_and_fences_mutation(plant):
    sim, _, execution, session = plant
    sim.execute("controls", OTHER, ControlsRequest(load=.8, rpm=1600))
    with pytest.raises(ServiceError) as error:
        sim.inference_snapshot(M, controller_session_id=session)
    assert error.value.code == "stale_telemetry"
    sim.execute("step", request=StepRequest(seconds=1))
    snapshots = [sim.inference_snapshot(machine, controller_session_id=session) for machine in (M, OTHER)]
    for snapshot in snapshots:
        c, sample = snapshot.context, snapshot.sample
        assert c.sample_id == snapshot.sample_id and c.state_revision == snapshot.revision
        assert c.generation == sim.generation and c.simulation_time == sample.payload.simulation_time
        assert (c.lifecycle, c.requested_load, c.commanded_rpm) == (
            sample.operational.lifecycle, sample.operational.requested_load, sample.operational.commanded_rpm)
        assert set(sample.payload.features.model_dump()) == {
            "air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear", "product_type",
        }
    assert snapshots[0].context.requested_load == .5 and snapshots[1].context.requested_load == .8
    original = proposal(sim, session)
    with ThreadPoolExecutor(max_workers=1) as worker:
        worker.submit(sim.execute, "controls", M, ControlsRequest(load=.6)).result(timeout=3)
    receipt = execution.process(*original, permit=allow)
    assert receipt.outcome == "rejected" and receipt.reason == "stale_telemetry"
    assert receipt.result_revision > original[1].state_revision
    assert sim.read(M).observation.requested_load == .6


def test_maintenance_and_reset_invalidate_context(plant):
    sim, _, execution, session = plant
    original = proposal(sim, session)
    sim.execute("stop", M)
    sim.execute("step", request=StepRequest(seconds=30))
    sim.execute("maintenance", M, MaintenanceRequest(kind="GENERAL_RECOVERY", duration_seconds=4))
    sim.execute("step", request=StepRequest(seconds=1))
    with pytest.raises(ServiceError) as error:
        sim.inference_snapshot(M, controller_session_id=session)
    assert error.value.code == "ineligible_machine"
    sim.execute("reset")
    with pytest.raises(ServiceError) as error:
        execution.process(*original, permit=allow)
    assert error.value.status == 412
    assert execution.open_session(sim.generation) != session


def test_concurrent_duplicate_returns_one_commit_and_rejects_conflicting_intent(plant):
    sim, history, execution, session = plant
    args = proposal(sim, session)
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(pool.map(lambda _: execution.process(*args, permit=allow), range(2)))
    first, second = receipts
    assert first == second and first.outcome == "executed"
    assert first.result_revision == args[1].state_revision + 1
    assert first.applied_state.requested_load == sim.read(M).observation.requested_load == .3
    assert first.applied_state.actual_rpm == args[0].sample.payload.features.rotational_speed
    assert history.receipts.delivery_status(first.receipt_id)["delivery"] == "pending"
    conflicting = args[2].model_copy(update={"expires_at": 20})
    with pytest.raises(ReceiptConflict, match="conflicting_command_identity"):
        execution.process(args[0], args[1], conflicting, permit=allow)
    assert sim.receipt_observation(M)[1] == first.result_revision


def test_shutdown_receipt_reports_stopping_and_actual_rpm(plant):
    sim, _, execution, session = plant
    snapshot, correlation, _ = proposal(sim, session)
    command = ControlledShutdown(command_id="stop", command="CONTROLLED_SHUTDOWN", issued_at=4,
                                 expires_at=5, parameters={"reason": "fixture"})
    result = execution.process(snapshot, correlation, command, permit=allow)
    assert result.outcome == "executed"
    assert result.applied_state.lifecycle == "STOPPING"
    assert result.applied_state.commanded_rpm == 0 < result.applied_state.actual_rpm
    assert result.applied_at_simulation_time == 4


@pytest.mark.parametrize(("permit", "expiry", "expected"), [
    (False, 5, ("rejected", "execution_not_permitted")),
    (True, 3, ("expired", "command_expired")),
])
def test_nonexecuted_receipts_have_no_applied_state(plant, permit, expiry, expected):
    sim, _, execution, session = plant
    args = proposal(sim, session, issued_at=2, expires_at=expiry)
    receipt = execution.process(*args, permit=lambda: permit)
    assert (receipt.outcome, receipt.reason) == expected
    assert receipt.applied_at_simulation_time is None and receipt.applied_state is None
    assert receipt.result_revision == args[1].state_revision


def test_ordinary_factory_rejects_internal_mechanical_execution(tmp_path):
    with isolated(tmp_path / "history.sqlite3", autonomous=False) as (sim, _, execution):
        sim.execute("start", M)
        sim.execute("step", request=StepRequest(seconds=4))
        session = execution.open_session(sim.generation)
        receipt = execution.process(*proposal(sim, session), permit=allow)
        assert receipt.reason == "autonomous_disabled" and sim.read(M).observation.requested_load == .5


def test_lost_ack_retries_identical_bytes_and_fences_next_mechanical_action(plant):
    sim, history, execution, session = plant
    first = execution.process(*proposal(sim, session), permit=allow)
    sim.execute("step", request=StepRequest(seconds=1))
    args = proposal(sim, session, command_id="second", parameters={"target_load": .2})
    with pytest.raises(ReceiptConflict, match="prior_command_unreconciled"):
        execution.process(*args, permit=allow)
    receiver = IsolatedReceiptReceiver(lose_ack=True)
    current = [100.0]
    outbox = ReceiptOutbox(history.receipts, clock=lambda: current[0])
    assert outbox.deliver_one(receiver)
    assert not outbox.deliver_one(receiver)
    assert history.receipts.delivery_status(first.receipt_id)["last_error"] == "transport_unavailable"
    current[0] += 1
    assert outbox.deliver_one(receiver)
    assert receiver.attempts == [canonical_bytes(first)] * 2
    assert history.receipts.delivery_status(first.receipt_id)["attempts"] == 2
    assert history.receipts.delivery_status(first.receipt_id)["delivery"] == "acknowledged"
    assert sim.inference_snapshot(M, controller_session_id=session).context.last_acked_receipt_id == first.receipt_id
    assert sim.inference_snapshot(OTHER, controller_session_id=session).context.last_acked_receipt_id is None
    assert sim.read(M).observation.requested_load == .3
    obsolete = execution.process(*args, permit=allow)
    assert obsolete.outcome == "rejected" and obsolete.reason == "receipt_context_changed"
    assert outbox.deliver_one(receiver)
    fresh = proposal(sim, session, command_id="fresh", parameters={"target_load": .2})
    assert execution.process(*fresh, permit=allow).applied_state.requested_load == .2


def test_conflicting_receipt_payload_is_held_without_retry(plant):
    sim, history, execution, session = plant
    receipt = execution.process(*proposal(sim, session), permit=allow)
    receiver = IsolatedReceiptReceiver()
    receiver.accepted[receipt.receipt_id] = canonical_bytes(receipt.model_copy(update={"reason": "different"}))
    outbox = ReceiptOutbox(history.receipts)
    assert outbox.deliver_one(receiver)
    assert not outbox.deliver_one(receiver)
    assert history.receipts.delivery_status(receipt.receipt_id)["last_error"] == "receipt_conflict"
    assert history.receipts.delivery_status(receipt.receipt_id)["delivery"] == "failed"


def test_service_unavailability_backs_off_and_retains_exhausted_receipt(plant):
    sim, history, execution, session = plant
    receipt = execution.process(*proposal(sim, session), permit=allow)

    class UnavailableFixture:
        def send(self, payload):
            raise TimeoutError("sensitive fixture details do not belong in storage")

    current = [100.0]
    outbox = ReceiptOutbox(history.receipts, clock=lambda: current[0])
    for delay in (1, 2, 4, 8, 16):
        assert outbox.deliver_one(UnavailableFixture())
        assert not outbox.deliver_one(UnavailableFixture())
        current[0] += delay
    assert not outbox.deliver_one(UnavailableFixture())
    execution.retire_session(session)
    assert history.receipts.prune_acknowledged(1e10) == 0
    status = history.receipts.delivery_status(receipt.receipt_id)
    assert (status["delivery"], status["attempts"], status["last_error"]) == ("failed", 5, "transport_unavailable")


def test_delayed_delivery_holds_no_simulator_or_history_lock(plant):
    sim, history, execution, session = plant
    receipt = execution.process(*proposal(sim, session), permit=allow)
    received, release = Event(), Event()

    class DelayedFixture(IsolatedReceiptReceiver):
        def send(self, payload):
            received.set()
            assert release.wait(3)
            return super().send(payload)

    outbox = ReceiptOutbox(history.receipts)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(outbox.deliver_one, DelayedFixture())
        try:
            assert received.wait(2)
            pool.submit(sim.execute, "reset").result(timeout=2)
            assert history.receipts.delivery_status(receipt.receipt_id)["retired"]
            assert history.receipts.delivery_status(receipt.receipt_id)["delivery"] == "in_flight"
        finally:
            release.set()
        assert pending.result(timeout=3)
    assert history.receipts.delivery_status(receipt.receipt_id)["delivery"] == "acknowledged"
    new_session = execution.open_session(sim.generation)
    assert history.receipts.last_acknowledged(new_session, M) is None
    assert sim.read(M).observation.requested_load == .5


def test_persisted_delivery_lease_and_historical_recovery_after_restart(tmp_path):
    database = tmp_path / "history.sqlite3"
    receiver = IsolatedReceiptReceiver()
    with isolated(database) as (sim, history, execution):
        sim.execute("start", M)
        sim.execute("step", request=StepRequest(seconds=4))
        session = execution.open_session(sim.generation)
        args = proposal(sim, session)
        receipt = execution.process(*args, permit=allow)
        claim = history.receipts.claim(100, lease=30, max_attempts=5, include_retired=False)
        assert receiver.send(claim.payload).disposition == "accepted"
    with isolated(database) as (sim, history, execution):
        assert history.receipts.delivery_status(receipt.receipt_id)["retired"]
        assert not ReceiptOutbox(history.receipts, clock=lambda: 129).deliver_one(receiver, include_retired=True)
        outbox = ReceiptOutbox(history.receipts, clock=lambda: 130)
        assert not outbox.deliver_one(receiver)
        assert outbox.deliver_one(receiver, include_retired=True)
        assert receiver.attempts == [canonical_bytes(receipt)] * 2
        assert not history.receipts.finish_delivery(claim, 131, error=None, retry_in=None)
        assert history.receipts.prune_acknowledged(131, limit=1) == 1
        assert history.receipts.delivery_status(receipt.receipt_id)["delivery"] == "acknowledged"
        with pytest.raises(ServiceError) as stale:
            execution.process(*args, permit=allow)
        assert stale.value.status == 412 and sim.read(M).observation.requested_load == .5


def test_retired_session_fences_even_same_generation_and_keeps_pending_payload(plant):
    sim, history, execution, session = plant
    args = proposal(sim, session)
    receipt = execution.process(*args, permit=allow)
    execution.retire_session(session)
    with pytest.raises(ReceiptConflict, match="inactive_controller_session"):
        execution.process(*args, permit=allow)
    with pytest.raises(ReceiptConflict, match="generation_already_has_session"):
        execution.open_session(sim.generation)
    assert history.receipts.prune_acknowledged(1e10) == 0
    assert history.receipts.delivery_status(receipt.receipt_id)["delivery"] == "pending"


def test_storage_failure_before_intent_never_applies_effect(plant):
    sim, history, execution, session = plant
    history._db.execute("""CREATE TRIGGER unavailable BEFORE INSERT ON command_receipts
        BEGIN SELECT RAISE(ABORT, 'fixture unavailable'); END""")
    args = proposal(sim, session)
    before = sim.receipt_observation(M)
    with pytest.raises(HistoryError):
        execution.process(*args, permit=allow)
    assert sim.receipt_observation(M) == before
    assert history.receipts.unresolved(session) == []


def test_storage_failure_after_effect_rolls_back_and_never_replays_intent(plant):
    sim, history, execution, session = plant
    history._db.execute("""CREATE TRIGGER unavailable BEFORE UPDATE OF payload ON command_receipts
        BEGIN SELECT RAISE(ABORT, 'fixture unavailable'); END""")
    args = proposal(sim, session)
    before = (sim.receipt_observation(M), history.cursor())
    with pytest.raises(HistoryError):
        execution.process(*args, permit=allow)
    assert (sim.receipt_observation(M), history.cursor()) == before
    assert sim.is_current(args[0])
    assert len(history.receipts.unresolved(session)) == 1
    history._db.execute("DROP TRIGGER unavailable")
    with pytest.raises(ReceiptConflict, match="execution_unresolved"):
        execution.process(*args, permit=allow)
    with pytest.raises(ReceiptConflict, match="prior_command_unreconciled"):
        execution.process(*proposal(sim, session, command_id="new"), permit=allow)
    assert execution.process(*proposal(sim, session, machine=OTHER), permit=allow).outcome == "executed"


def test_process_exit_after_mutation_recovers_only_unresolved_intent(tmp_path):
    database = tmp_path / "interruption.sqlite3"
    worker = """
import os
import sys
from backend.tests.test_durable_execution import isolated, proposal, allow, M
from backend.schemas import StepRequest
with isolated(sys.argv[1]) as (sim, history, execution):
    sim.execute('start', M)
    sim.execute('step', request=StepRequest(seconds=4))
    session = execution.open_session(sim.generation)
    print(session, flush=True)
    def interrupted(receipt):
        assert receipt.applied_state.requested_load == sim.read(M).observation.requested_load == .3
        os._exit(17)
    history.receipts.resolve = interrupted
    execution.process(*proposal(sim, session), permit=allow)
"""
    result = subprocess.run([sys.executable, "-c", worker, str(database)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 17, result.stderr
    with isolated(database) as (sim, history, execution):
        unresolved, = history.receipts.unresolved(result.stdout.strip())
        status = history.receipts.delivery_status(unresolved["receipt_id"])
        assert status["retired"] and status["delivery"] == "unresolved"
        assert not ReceiptOutbox(history.receipts).deliver_one(IsolatedReceiptReceiver(), include_retired=True)
        assert sim.read(M).observation.requested_load == .5
        assert execution.open_session(sim.generation) != result.stdout.strip()


def test_existing_history_migrates_without_rewriting_rows(tmp_path):
    database = tmp_path / "v1.sqlite3"
    with sqlite3.connect(database) as connection:
        for statement in _SCHEMA:
            connection.execute(statement)
        connection.execute("PRAGMA user_version = 1")
        connection.execute("INSERT INTO runs (run_id, started_at) VALUES ('old', 'oldtime')")
        connection.execute("INSERT INTO generations (generation, run_id, started_at, reason) VALUES ('oldgen', 'old', 'oldtime', 'startup')")
        connection.execute("""INSERT INTO records (generation, machine_id, kind, record_key, simulation_time, payload)
            VALUES ('oldgen', 'machine_001', 'event', 'old-event', 1, '{"type":"FIXTURE"}')""")
    with isolated(database) as (sim, history, execution):
        assert history._db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert history._db.execute("SELECT payload FROM records WHERE record_key='old-event'").fetchone()[0] == '{"type":"FIXTURE"}'
        assert execution.open_session(sim.generation)


def test_no_public_v2_or_receipt_routes():
    with TestClient(create_app(Settings())) as client:
        assert client.post("/v2/predict", json={}).status_code == 404
        assert client.post("/v2/receipts", json={}).status_code == 404
        assert client.get("/api/v1/intelligence/status").json()["mode"] == "monitoring_only"


def test_durable_execution_requires_file_backed_history():
    history = HistoryStore(":memory:")
    simulation = SimulationService(Settings(), history)
    try:
        with pytest.raises(ValueError, match="persistent simulator history"):
            DurableExecution(simulation)
    finally:
        simulation.close()
        history.close()


def test_review_fixtures_preserve_v1_and_project_to_internal_receipts():
    fixture = Path(__file__).resolve().parents[2] / "contracts/drafts/f02b-fixtures.json"
    messages = json.loads(fixture.read_text())["messages"]
    request = InferenceRequest.model_validate(messages["v1_request"])
    response = Prediction.model_validate_json(json.dumps(messages["v1_response"]))
    assert response.correlation == request.correlation
    assert messages["v2_request"]["telemetry"] == messages["v1_request"]["telemetry"]
    assert messages["v2_response"]["correlation"] == response.correlation.model_dump(mode="json")
    for name in ("executed_reduction", "executed_shutdown", "rejected"):
        wire = messages[name].copy()
        assert wire.pop("schema_version") == "2.0.0"
        receipt = ExecutionReceipt.model_validate(wire)
        assert json.loads(canonical_bytes(receipt)) == wire
    for name in ("accepted", "duplicate"):
        wire = messages[name].copy()
        assert wire.pop("schema_version") == "2.0.0"
        assert ReceiptAcknowledgement.model_validate(wire).disposition == name


def test_cannot_reserve_intent_inside_uncommitted_history_transaction(plant):
    sim, history, execution, session = plant
    before = sim.receipt_observation(M)
    with pytest.raises(HistoryError, match="transaction boundary"), sim.recording_transaction():
        execution.process(*proposal(sim, session), permit=allow)
    assert history.receipts.unresolved(session) == [] and sim.receipt_observation(M) == before


def test_reset_failure_keeps_session_active_and_generation_current(plant):
    sim, history, execution, session = plant
    args = proposal(sim, session)
    history._db.execute("""CREATE TRIGGER unavailable BEFORE UPDATE OF retired ON controller_sessions
        BEGIN SELECT RAISE(ABORT, 'fixture unavailable'); END""")
    with pytest.raises(HistoryError):
        sim.execute("reset")
    assert sim.generation == args[1].generation and sim.is_current(args[0])
    history.receipts.require_active(session, sim.generation)
    assert execution.process(*args, permit=allow).outcome == "executed"


def test_scheduler_rotates_after_revision_invalidation_and_fences_epoch(plant):
    sim, _, _, _ = plant
    dispatched = []

    class PredictionFixture:
        def status(self):
            return SimpleNamespace(availability="available")

        def infer(self, identifier, *, expected, permit):
            assert permit() and sim.is_current(expected)
            dispatched.append(identifier)
            sim.execute("controls", identifier, ControlsRequest(load=.4))
            return SimpleNamespace(disposition="accepted")

    async def verify():
        player = Playback(sim, PredictionFixture(), sim.settings)
        try:
            player.play()
            for machine in (M, OTHER):
                batch = player._schedule_inference(sim.read(), player._epoch)
                player._infer(batch)
                assert dispatched[-1] == machine and player.status().inference_status == "invalidated"
                sim.execute("step", request=StepRequest(seconds=1))
            assert dispatched == [M, OTHER]
            batch = player._schedule_inference(sim.read(), player._epoch)
            player.pause()
            player._infer(batch)
            assert dispatched == [M, OTHER] and player.status().inference_status == "invalidated"
        finally:
            await player.close()

    asyncio.run(verify())
