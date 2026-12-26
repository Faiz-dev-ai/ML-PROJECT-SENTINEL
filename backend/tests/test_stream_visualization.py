from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.realtime.models import HEARTBEAT_SUBPROTOCOL


ROOT = "/api/v1"
STREAM = ROOT + "/stream"
MACHINES = ROOT + "/machines"
MACHINE = MACHINES + "/machine_001"
STEP = ROOT + "/simulation/step"
SCHEDULER = ROOT + "/scheduler"


def generation_header(client):
    generation = client.get(SCHEDULER).raise_for_status().json()["generation"]
    return {"X-Simulation-Generation": generation}


def snapshot(client, *, heartbeat=False):
    with client.websocket_connect(STREAM, subprotocols=[HEARTBEAT_SUBPROTOCOL] if heartbeat else []) as socket:
        assert socket.accepted_subprotocol == (HEARTBEAT_SUBPROTOCOL if heartbeat else None)
        frame = socket.receive_json()
    assert (frame["type"], frame["schema_version"], frame["sequence"]) == ("snapshot", "1.0.0", 1)
    return frame


def test_live_cycles_match_machine_views_and_aligned_telemetry_history():
    with TestClient(create_app(Settings(machine_count=2))) as client:
        headers = generation_header(client)
        client.post(MACHINE + "/start", headers=headers).raise_for_status()
        client.post(STEP, json={"seconds": 1}, headers=headers).raise_for_status()
        assert [row["completed_cycles"] for row in snapshot(client)["state"]["machines"]] == [0, 0]

        client.post(STEP, json={"seconds": 3}, headers=headers).raise_for_status()
        live = {row["machine_id"]: row for row in snapshot(client)["state"]["machines"]}
        rest = client.get(MACHINES).raise_for_status().json()
        archived = client.get(ROOT + "/history/telemetry", params={"from_time": 4, "to_time": 4}).raise_for_status().json()
        for view in rest:
            machine_id = view["observation"]["machine_id"]
            old_payload = next(row["payload"] for row in archived["items"] if row["machine_id"] == machine_id)
            assert live[machine_id]["completed_cycles"] == view["completed_cycles"] == old_payload["operational"]["completed_process_cycles"]
            assert "physics_sample_time_seconds" not in view
            assert set(old_payload["telemetry"]["features"]) == {
                "air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear", "product_type",
            }
        assert live["machine_001"]["completed_cycles"] == 2
        assert live["machine_002"]["completed_cycles"] == 0


def test_physics_time_tracks_positive_steps_not_commands_or_cached_samples():
    with TestClient(create_app(Settings(machine_count=1, sample_interval=5))) as client:
        headers = generation_header(client)
        client.post(MACHINE + "/start", headers=headers).raise_for_status()
        client.post(STEP, json={"seconds": 0}, headers=headers).raise_for_status()
        initial = snapshot(client)["state"]["machines"][0]
        assert initial["physics_sample_time_seconds"] is None and initial["torque_nm"] is None

        client.post(STEP, json={"seconds": .25}, headers=headers).raise_for_status()
        stepped = snapshot(client)["state"]
        machine = stepped["machines"][0]
        assert machine["physics_sample_time_seconds"] == stepped["simulation_time"] == .25
        assert machine["torque_nm"] is not None and machine["actual_rpm"] > 0
        cached = client.get(MACHINE + "/telemetry").raise_for_status().json()
        assert cached["simulation_time"] == .25 and cached["payload"]["simulation_time"] == 0

        client.patch(MACHINE + "/controls", json={"rpm": 1800}, headers=headers).raise_for_status()
        client.patch(SCHEDULER, json={"speed": .1, "step_seconds": 60}, headers=headers).raise_for_status()
        client.post(SCHEDULER + "/play", headers=headers).raise_for_status()
        client.post(SCHEDULER + "/pause", headers=headers).raise_for_status()
        client.post(STEP, json={"seconds": 0}, headers=headers).raise_for_status()
        assert client.post(STEP, json={"seconds": 61}, headers=headers).status_code == 422
        paused = snapshot(client)["state"]
        assert not paused["scheduler"]["playing"]
        assert paused["machines"][0] == {**machine, "commanded_rpm": 1800}

        client.post(STEP, json={"seconds": .25}, headers=headers).raise_for_status()
        assert snapshot(client)["state"]["machines"][0]["physics_sample_time_seconds"] == .5


def test_legacy_and_negotiated_reconnect_resume_snapshot_and_reset_clears_physics_time():
    with TestClient(create_app(Settings(machine_count=1))) as client:
        headers = generation_header(client)
        client.post(MACHINE + "/start", headers=headers).raise_for_status()
        client.post(STEP, json={"seconds": 2}, headers=headers).raise_for_status()
        with client.websocket_connect(STREAM) as legacy:
            before = legacy.receive_json()
            assert before == snapshot(client, heartbeat=True)
            machine = before["state"]["machines"][0]
            assert machine["completed_cycles"] == 1 and machine["physics_sample_time_seconds"] == 2

            client.post(ROOT + "/simulation/reset", headers=headers).raise_for_status()
            update = legacy.receive_json()
        assert (update["type"], update["sequence"]) == ("update", 2)
        after = snapshot(client, heartbeat=True)["state"]
        assert after == update["state"]
        assert after["run_id"] == before["state"]["run_id"]
        assert after["generation"] != before["state"]["generation"]
        assert after["simulation_time"] == after["machines"][0]["completed_cycles"] == 0
        assert after["machines"][0]["physics_sample_time_seconds"] is None
