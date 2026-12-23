"""Run with python -m backend.tests.demo_intelligence. All predictions are fixtures."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import httpx
from fastapi.testclient import TestClient

from backend.config import IntelligenceSettings, Settings
from backend.main import create_app
from backend.tests.f07_fixture import FixtureClient, fixture_prediction


def main():
    settings = IntelligenceSettings(base_url="https://fixture.invalid", allow_autonomous=True)
    scenarios = iter(("monitor", "reduce", "duplicate", "invalid", "timeout", "reset"))
    entered, release = Event(), Event()

    def handler(request, data):
        case = next(scenarios)
        if case == "timeout":
            raise httpx.ReadTimeout("intentional test fixture timeout", request=request)
        if case == "reset":
            entered.set()
            if not release.wait(5):
                raise RuntimeError("Test fixture was not released")
        params = {"target_load": .05 if case == "invalid" else .3}
        command_id = "reduce" if case == "duplicate" else case
        return httpx.Response(200, json=fixture_prediction(data, parameters=params, command_id=command_id))

    fixture = FixtureClient(settings, handler)
    app = create_app(Settings(allow_legacy_unguarded_commands=True, intelligence=settings), intelligence_client_factory=lambda: fixture)
    root = "/api/v1"
    machine = root + "/machines/machine_001"
    simulation = root + "/simulation"

    print("TEST FIXTURE ONLY. Predictions are synthetic, with no trained model or live service.")
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        client.post(machine + "/start").raise_for_status()
        client.post(simulation + "/step", json={"seconds": 4}).raise_for_status()
        result = client.post(machine + "/inference").raise_for_status().json()
        assert result["intervention"]["reason"] == "monitoring_only"
        assert result["provenance"] == "test_fixture"
        features = fixture.requests[0][1]["telemetry"]["features"]
        assert set(features) == {
            "air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear", "product_type",
        }
        print(f"Telemetry sent with six observable fields: {features}")
        print(f"Fixture response validated: {result['prediction']['model_version']}. Monitoring recorded no action.")

        client.patch(root + "/intelligence/mode", json={"mode": "autonomous"}).raise_for_status()
        result = client.post(machine + "/inference").raise_for_status().json()["intervention"]
        assert result["outcome"] == "executed" and result["applied_state"]["requested_load"] == .3
        before = client.get(machine + "/telemetry").raise_for_status().json()["payload"]["features"]["torque"]
        client.post(simulation + "/step", json={"seconds": 1}).raise_for_status()
        after = client.get(machine + "/telemetry").raise_for_status().json()["payload"]["features"]["torque"]
        assert before == 40 and after == 30
        print(f"Authorized load reduction to 0.3. Torque after stepping: {before} -> {after} Nm.")

        for expected in ("duplicate_command", "outside_control_envelope"):
            outcome = client.post(machine + "/inference").raise_for_status().json()["intervention"]
            assert outcome["reason"] == expected and outcome["outcome"] == "rejected"
            print(f"Intervention rejected: {expected}")
        timeout = client.post(machine + "/inference")
        assert timeout.status_code == 504
        print(f"Simulated timeout: HTTP {timeout.status_code} {timeout.json()['error']['code']}")

        pending = pool.submit(client.post, machine + "/inference")
        try:
            assert entered.wait(3)
            reset = client.post(simulation + "/reset").raise_for_status().json()
            assert reset["simulation_time"] == 0
        finally:
            release.set()
        outcome = pending.result(timeout=5).raise_for_status().json()
        assert outcome["disposition"] == "stale_response" and not outcome["intervention"]["authorized"]
        assert client.get(machine).raise_for_status().json()["observation"]["lifecycle"] == "OFFLINE"
        print("Reset while inference was pending: stale response recorded. Machine remains OFFLINE.")
    assert fixture.closed


if __name__ == "__main__":
    main()
