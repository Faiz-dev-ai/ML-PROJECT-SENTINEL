import asyncio
from threading import Event

from fastapi.testclient import TestClient
from starlette.websockets import WebSocket, WebSocketDisconnect
import pytest

from backend.api import realtime
from backend.config import Settings
from backend.main import create_app
from backend.realtime.models import HEARTBEAT_SUBPROTOCOL

STREAM = "/api/v1/stream"


@pytest.fixture(autouse=True)
def quick_intervals(monkeypatch):
    monkeypatch.setattr(realtime, "HEARTBEAT_SECONDS", .04)
    monkeypatch.setattr(realtime, "STREAM_POLL_SECONDS", .01)


def test_paused_heartbeat_preserves_simulation_and_history_and_legacy_stream():
    app = create_app(Settings())
    with TestClient(app) as client:
        simulation = app.state.simulation
        with (
            client.websocket_connect(STREAM, subprotocols=[HEARTBEAT_SUBPROTOCOL]) as socket,
            client.websocket_connect(STREAM) as legacy,
        ):
            snapshot = socket.receive_json()
            assert snapshot == legacy.receive_json()
            assert socket.accepted_subprotocol == HEARTBEAT_SUBPROTOCOL
            assert legacy.accepted_subprotocol is None
            assert snapshot["type"] == "snapshot"
            assert not snapshot["state"]["scheduler"]["playing"]
            revision = simulation._revision
            sample_revision = simulation._sample_revision
            for _ in range(3):
                assert socket.receive_json() == {"schema_version": "1.0.0", "type": "heartbeat", "sequence": 1}
            assert simulation._revision == revision
            assert simulation._sample_revision == sample_revision
            assert simulation.generation == snapshot["state"]["generation"]
            assert simulation.history.cursor() == snapshot["history_cursor"]
            assert all(machine.observation.state.actual_rpm == 0 for machine in simulation.read().machines)
            assert simulation.read().simulation_time == 0

            response = client.post("/api/v1/simulation/step", json={"seconds": 1},
                                   headers={"X-Simulation-Generation": simulation.generation})
            response.raise_for_status()
            legacy_update = legacy.receive_json()
            assert legacy_update["type"] == "update" and legacy_update["sequence"] == 2
            assert legacy_update["history_cursor"] > snapshot["history_cursor"]
            for _ in range(6):
                message = socket.receive_json()
                if message["type"] != "heartbeat":
                    assert message == legacy_update
                    break
                assert message["sequence"] == 1
            else:
                pytest.fail("Heartbeat client did not receive the state update")
            assert socket.receive_json() == {"schema_version": "1.0.0", "type": "heartbeat", "sequence": 2}


def test_disconnect_releases_stream_reader(monkeypatch):
    finished = Event()
    original = realtime._wait_for_disconnect

    async def watch_reader(socket):
        try:
            await original(socket)
        finally:
            finished.set()

    monkeypatch.setattr(realtime, "_wait_for_disconnect", watch_reader)
    with TestClient(create_app(Settings())) as client:
        with client.websocket_connect(STREAM, subprotocols=[HEARTBEAT_SUBPROTOCOL]) as socket:
            assert socket.receive_json()["type"] == "snapshot"
            assert socket.receive_json()["type"] == "heartbeat"
        assert finished.wait(1)


def test_blocked_heartbeat_send_is_cancelled_without_blocking_another_client(monkeypatch):
    monkeypatch.setattr(realtime, "STREAM_SEND_TIMEOUT_SECONDS", .2)
    waiting = Event()
    cancelled = Event()
    original = WebSocket.send_text

    async def stall_heartbeat(socket, data):
        if socket.query_params.get("fixture_slow") and '"type":"heartbeat"' in data:
            waiting.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
        else:
            await original(socket, data)

    monkeypatch.setattr(WebSocket, "send_text", stall_heartbeat)
    with TestClient(create_app(Settings())) as client:
        with client.websocket_connect(STREAM + "?fixture_slow=1", subprotocols=[HEARTBEAT_SUBPROTOCOL]) as slow:
            assert slow.receive_json()["type"] == "snapshot"
            assert waiting.wait(1)
            with client.websocket_connect(STREAM, subprotocols=[HEARTBEAT_SUBPROTOCOL]) as fast:
                assert fast.receive_json()["type"] == "snapshot"
                assert fast.receive_json()["type"] == "heartbeat"
            with pytest.raises(WebSocketDisconnect) as disconnect:
                slow.receive_json()
            assert disconnect.value.code == 1013
            assert cancelled.is_set()
