import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep

import httpx
import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.config import IntelligenceSettings, Settings
from backend.main import create_app
from backend.realtime.history import HistoryError, HistoryStore, Record
from backend.realtime.models import HistoryQuery
from backend.tests.f07_fixture import FixtureClient, fixture_prediction

ROOT = "/api/v1"
SCHED = ROOT + "/scheduler"
STEP = ROOT + "/simulation/step"
RESET = ROOT + "/simulation/reset"
MACHINE = ROOT + "/machines/machine_001"
STREAM = ROOT + "/stream"
HISTORY = ROOT + "/history/"


def post(client, path, body=None):
    response = client.post(path, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def eventually(action, condition, timeout=4):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        value = action()
        if condition(value):
            return value
        sleep(.01)
    pytest.fail(f"Condition did not become true. Last observation: {value!r}")


def test_history_restart_reset_and_pagination(tmp_path):
    settings = Settings(allow_legacy_unguarded_commands=True, history_database=str(tmp_path / "history.sqlite3"), machine_count=1)
    with TestClient(create_app(settings)) as client:
        first_run = client.get(HISTORY + "runs").json()["items"][0]["run_id"]
        first = client.get(SCHED).json()["generation"]
        post(client, MACHINE + "/start")
        post(client, STEP, {"seconds": 4})
        assert post(client, RESET)["simulation_time"] == 0
        second = client.get(SCHED).json()["generation"]
        assert second != first
        page = client.get(HISTORY + "telemetry", params={"limit": 1, "generation": first}).json()
        assert page["items"][0]["simulation_time"] == 0
        next_page = client.get(HISTORY + "telemetry", params={
            "after": page["next_after"], "generation": first, "from_time": 4, "to_time": 4,
            "machine_id": "machine_001",
        }).json()
        assert next_page["items"][0]["payload"]["telemetry"]["features"]["tool_wear"] == 6
        assert next_page["next_after"] is None
        for params in ({"limit": 201}, {"after": -1}, {"from_time": 2, "to_time": 1}, {"from_time": "nan"}):
            assert client.get(HISTORY + "telemetry", params=params).status_code == 422

    with TestClient(create_app(settings)) as restarted:
        runs = restarted.get(HISTORY + "runs").json()["items"]
        assert len(runs) == 2 and runs[0]["ended_at"] is not None
        assert runs[0]["run_id"] == first_run and runs[1]["run_id"] != first_run
        generations = restarted.get(HISTORY + f"runs/{first_run}/generations").json()["items"]
        assert [row["generation"] for row in generations] == [first, second]
        assert len(restarted.get(HISTORY + "telemetry", params={"generation": first}).json()["items"]) == 2
        assert restarted.get(ROOT + "/simulation").json()["simulation_time"] == 0
        assert restarted.get(MACHINE).json()["observation"]["lifecycle"] == "OFFLINE"


def test_database_duplicates_and_transaction_failure(tmp_path):
    store = HistoryStore(str(tmp_path / "history.sqlite3"))
    try:
        store.add_generation("g1", "startup")
        row = Record("g1", "machine_001", "event", "one", 0, {"type": "FAULT_SCHEDULED"})
        store.append([row, row])
        assert len(store.records(HistoryQuery())) == 1
        second = Record("g1", "machine_001", "event", "two", 2, {})
        invalid = Record("missing_generation", "machine_001", "event", "three", 2, {})
        with pytest.raises(HistoryError):
            with store.transaction():
                store.append([second, invalid])
        assert len(store.records(HistoryQuery())) == 1
    finally:
        store.close()


def test_history_rejects_unknown_schema_without_creating_run(tmp_path):
    database = tmp_path / "future.sqlite3"
    import sqlite3
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA user_version = 999")
    with pytest.raises(HistoryError, match="Unsupported history database version"):
        HistoryStore(str(database))
    with sqlite3.connect(database) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 999
        assert connection.execute("SELECT name FROM sqlite_master WHERE name = 'runs'").fetchone() is None


def test_multimachine_tick_storage_failure_is_atomic():
    app = create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=2, sample_interval=1))
    with TestClient(app) as client:
        for identifier in ("machine_001", "machine_002"):
            post(client, ROOT + f"/machines/{identifier}/start")
        store = app.state.simulation.history
        store._db.execute("""CREATE TRIGGER reject_second BEFORE INSERT ON records
                          WHEN NEW.machine_id = 'machine_002' AND NEW.simulation_time > 0
                          BEGIN SELECT RAISE(ABORT, 'test'); END""")
        response = client.post(STEP, json={"seconds": 1})
        assert response.status_code == 503
        assert client.get(ROOT + "/simulation").json()["simulation_time"] == 0
        assert len(client.get(HISTORY + "telemetry").json()["items"]) == 2
        for identifier in ("machine_001", "machine_002"):
            assert client.get(ROOT + f"/machines/{identifier}").json()["observation"]["state"]["actual_rpm"] == 0


def test_failed_reset_storage_leaves_live_state_intact():
    app = create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=1))
    with TestClient(app) as client:
        post(client, MACHINE + "/start")
        post(client, STEP, {"seconds": 2})
        before = client.get(SCHED).json()
        store = app.state.simulation.history
        store._db.execute("""CREATE TRIGGER reject_reset BEFORE INSERT ON generations
                          WHEN NEW.reason = 'reset' BEGIN SELECT RAISE(ABORT, 'test'); END""")
        response = client.post(RESET)
        assert response.status_code == 503 and response.json()["error"]["code"] == "history_unavailable"
        assert client.get(SCHED).json() == before
        assert client.get(MACHINE).json()["observation"]["lifecycle"] == "RUNNING"


def test_event_history_uses_observable_events():
    with TestClient(create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=1))) as client:
        post(client, MACHINE + "/faults", {
            "fault_id": "hidden-id", "kind": "COOLING", "severity": .2, "injection_time": 1,
        })
        post(client, MACHINE + "/maintenance", {"kind": "REPAIR_COOLING", "duration_seconds": 2})
        post(client, STEP, {"seconds": 3})
        events = client.get(HISTORY + "event").json()["items"]
        assert [event["payload"]["type"] for event in events] == [
            "FAULT_SCHEDULED", "MAINTENANCE_STARTED", "FAULT_INJECTED", "MAINTENANCE_COMPLETED", "RECOVERED",
        ]
        assert "hidden-id" not in str(events) and "severity" not in str(events)
        with client.websocket_connect(STREAM) as socket:
            machine = socket.receive_json()["state"]["machines"][0]
            assert not machine["fault_active"] and not machine["maintenance_active"]


def test_play_pause_resume_speed_manual_conflict_and_shutdown():
    app = create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=1, sample_interval=.25))
    with TestClient(app) as client:
        worker = app.state.playback
        assert client.get(SCHED).json()["playing"] is False
        assert client.patch(SCHED, json={"speed": 0}).status_code == 422
        assert client.patch(SCHED, json={"step_seconds": 100}).status_code == 422
        status = client.patch(SCHED, json={"speed": 16, "step_seconds": .25}).json()
        assert status["speed"] == 16 and status["step_seconds"] == .25
        post(client, MACHINE + "/start")
        client.patch(SCHED, json={"speed": .1})
        post(client, SCHED + "/play")
        sleep(.04)
        assert client.get(SCHED).json()["simulation_time"] == 0
        client.patch(SCHED, json={"speed": 16})
        for _ in range(4):
            assert post(client, SCHED + "/play")["playing"]
        assert app.state.playback._task is worker._task
        eventually(lambda: client.get(SCHED).json(), lambda data: data["simulation_time"] >= .5)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: client.post(STEP, json={"seconds": 1}), range(4)))
        assert all(item.status_code == 409 for item in results)
        paused = post(client, SCHED + "/pause")["simulation_time"]
        sleep(.08)
        assert client.get(SCHED).json()["simulation_time"] == paused
        assert post(client, STEP, {"seconds": .25})["simulation_time"] == paused + .25
        post(client, SCHED + "/resume")
        eventually(lambda: client.get(SCHED).json(), lambda data: data["simulation_time"] > paused + .25)
        assert post(client, RESET)["simulation_time"] == 0
        assert not client.get(SCHED).json()["playing"]
        post(client, SCHED + "/play")
    assert worker._task.done()
    assert app.state.playback is None


def test_websocket_clients_order_and_reconnect():
    with TestClient(create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=1))) as client:
        with client.websocket_connect(STREAM) as first, client.websocket_connect(STREAM) as second:
            a, b = first.receive_json(), second.receive_json()
            assert a == b and a["type"] == "snapshot" and a["sequence"] == 1
            post(client, MACHINE + "/start")
            post(client, STEP, {"seconds": 2})
            for socket in (first, second):
                seq = 1
                while True:
                    message = socket.receive_json()
                    assert message["sequence"] == seq + 1
                    seq = message["sequence"]
                    if message["state"]["simulation_time"] == 2:
                        assert message["schema_version"] == "1.0.0"
                        assert message["state"]["machines"][0]["actual_rpm"] > 0
                        assert message["records"][0]["kind"] == "telemetry"
                        break
        post(client, RESET)
        with client.websocket_connect(STREAM) as reconnect:
            message = reconnect.receive_json()
            assert message["type"] == "snapshot" and message["sequence"] == 1
            assert message["state"]["generation"] != a["state"]["generation"]
            assert message["history_cursor"] > a["history_cursor"]
        with pytest.raises(WebSocketDisconnect) as blocked:
            with client.websocket_connect(STREAM, headers={"Origin": "https://invalid.example"}):
                pass
        assert blocked.value.code == 1008


def test_slow_websocket_coalesces_and_resyncs(monkeypatch):
    waiting, release = Event(), Event()
    original = WebSocket.send_text

    async def delayed(socket, data):
        if socket.query_params.get("fixture_slow") and not waiting.is_set():
            waiting.set()
            await asyncio.to_thread(release.wait, 3)
        return await original(socket, data)

    monkeypatch.setattr(WebSocket, "send_text", delayed)
    app = create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=1))
    with TestClient(app) as client, client.websocket_connect(STREAM + "?fixture_slow=1") as slow:
        try:
            assert waiting.wait(2)
            with client.websocket_connect(STREAM) as fast:
                assert fast.receive_json()["type"] == "snapshot"
            post(client, MACHINE + "/start")
            post(client, STEP, {"seconds": 2})
            store = app.state.simulation.history
            store.append(Record(app.state.simulation.generation, "machine_001", "event", str(i), 2,
                                {"type": "FIXTURE"}) for i in range(101))
        finally:
            release.set()
        assert slow.receive_json()["type"] == "snapshot"
        message = slow.receive_json()
        assert message["type"] == "resync" and message["sequence"] == 2
        assert message["state"]["simulation_time"] == 2 and message["records"] == []


def intelligence_app(handler, **settings):
    config = IntelligenceSettings(base_url="https://fixture.invalid", allow_autonomous=True)
    client = FixtureClient(config, handler)
    app = create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=1, sample_interval=.25, playback_step=.25,
                              intelligence=config, **settings), intelligence_client_factory=lambda: client)
    return app, client


def test_scheduled_inference_can_commit_fresh_intervention():
    def handler(_, data):
        return httpx.Response(200, json=fixture_prediction(data))
    app, fixture = intelligence_app(handler, scheduled_inference=True)
    with TestClient(app) as client:
        post(client, MACHINE + "/start")
        post(client, STEP, {"seconds": 4})
        assert client.patch(ROOT + "/intelligence/mode", json={"mode": "autonomous"}).status_code == 200
        assert client.patch(SCHED, json={"speed": 16}).status_code == 200
        post(client, SCHED + "/play")
        records = eventually(lambda: client.get(HISTORY + "intervention").json()["items"],
                             lambda items: any(record["payload"]["outcome"] == "executed" for record in items))
        post(client, SCHED + "/pause")
        assert records[0]["payload"]["provenance"] == "test_fixture"
        assert client.get(MACHINE).json()["observation"]["requested_load"] == .3
        assert set(fixture.requests[0][1]["telemetry"]["features"]) == {
            "air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear", "product_type",
        }
        assert client.get(HISTORY + "prediction").json()["items"][0]["payload"]["disposition"] == "accepted"
    assert fixture.closed


def test_slow_scheduled_inference_does_not_queue_or_apply_stale_result():
    entered, release = Event(), Event()
    def handler(_, data):
        entered.set()
        assert release.wait(3)
        return httpx.Response(200, json=fixture_prediction(data))

    app, fixture = intelligence_app(handler, scheduled_inference=True, inference_window=.05)
    with TestClient(app) as client:
        post(client, MACHINE + "/start")
        post(client, STEP, {"seconds": 4})
        client.patch(ROOT + "/intelligence/mode", json={"mode": "autonomous"})
        client.patch(SCHED, json={"speed": 16})
        post(client, SCHED + "/play")
        try:
            assert entered.wait(2)
            eventually(lambda: client.get(SCHED).json(), lambda data: data["simulation_time"] >= 5)
            assert len(fixture.requests) == 1
            post(client, SCHED + "/pause")
        finally:
            release.set()
        rows = eventually(lambda: client.get(HISTORY + "prediction").json()["items"], bool)
        assert rows[0]["payload"]["disposition"] == "stale_response"
        assert rows[0]["payload"]["intervention"]["outcome"] == "rejected"
        assert client.get(MACHINE).json()["observation"]["requested_load"] == .5


def test_reset_rejects_outstanding_scheduled_intervention():
    entered, release = Event(), Event()

    def handler(_, data):
        entered.set()
        assert release.wait(3)
        return httpx.Response(200, json=fixture_prediction(data))

    app, _ = intelligence_app(handler, scheduled_inference=True)
    with TestClient(app) as client:
        post(client, MACHINE + "/start")
        post(client, STEP, {"seconds": 4})
        client.patch(ROOT + "/intelligence/mode", json={"mode": "autonomous"})
        client.patch(SCHED, json={"speed": 16})
        original_generation = client.get(SCHED).json()["generation"]
        post(client, SCHED + "/play")
        try:
            assert entered.wait(2)
            post(client, RESET)
        finally:
            release.set()
        records = eventually(lambda: client.get(HISTORY + "prediction").json()["items"], bool)
        assert records[0]["generation"] == original_generation
        assert records[0]["payload"]["disposition"] == "stale_response"
        assert client.get(MACHINE).json()["observation"]["requested_load"] == .5
        assert client.get(SCHED).json()["generation"] != original_generation


def test_inference_outcome_write_failure_rolls_back_intervention():
    def handler(_, data):
        return httpx.Response(200, json=fixture_prediction(data))

    app, _ = intelligence_app(handler)
    with TestClient(app) as client:
        post(client, MACHINE + "/start")
        post(client, STEP, {"seconds": 4})
        client.patch(ROOT + "/intelligence/mode", json={"mode": "autonomous"})
        store = app.state.simulation.history
        store._db.execute("""CREATE TRIGGER reject_outcome BEFORE INSERT ON records
                          WHEN NEW.kind = 'intervention' BEGIN SELECT RAISE(ABORT, 'test'); END""")
        assert client.post(MACHINE + "/inference").status_code == 503
        assert client.get(MACHINE).json()["observation"]["requested_load"] == .5
        assert client.get(HISTORY + "prediction").json()["items"] == []
        assert client.get(MACHINE + "/predictions").json() == []
        store._db.execute("DROP TRIGGER reject_outcome")
        result = post(client, MACHINE + "/inference")
        assert result["intervention"]["outcome"] == "executed"


def test_failed_automatic_tick_pauses_without_publishing_candidate():
    app = create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=1))
    with TestClient(app) as client:
        post(client, MACHINE + "/start")
        store = app.state.simulation.history
        store._db.execute("""CREATE TRIGGER reject_tick BEFORE INSERT ON records
                          WHEN NEW.simulation_time > 0 BEGIN SELECT RAISE(ABORT, 'test'); END""")
        client.patch(SCHED, json={"speed": 16})
        post(client, SCHED + "/play")
        paused = eventually(lambda: client.get(SCHED).json(), lambda status: not status["playing"])
        assert paused["last_error"] == "history_unavailable"
        assert paused["simulation_time"] == 0
        assert client.get(MACHINE).json()["observation"]["state"]["actual_rpm"] == 0
        assert len(client.get(HISTORY + "telemetry").json()["items"]) == 1


def test_failure_history_survives_reset():
    with TestClient(create_app(Settings(allow_legacy_unguarded_commands=True, machine_count=1))) as client:
        post(client, MACHINE + "/start")
        for _ in range(6):
            post(client, STEP, {"seconds": 60})
        generation = client.get(SCHED).json()["generation"]
        assert client.get(MACHINE).json()["observation"]["lifecycle"] == "FAILED"
        post(client, RESET)
        events = client.get(HISTORY + "event", params={"generation": generation}).json()["items"]
        assert any(event["payload"] == {"type": "FAILURE"} for event in events)
