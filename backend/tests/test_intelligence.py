from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.config import IntelligenceSettings, Settings
from backend.main import create_app
from backend.tests.f07_fixture import FixtureClient, fixture_prediction
from simulation.faults.fault_engine import FaultMachine

P = "/api/v1"
M = P + "/machines/machine_001"
S = P + "/simulation"
I = P + "/intelligence"


pytestmark = pytest.mark.usefixtures("legacy_local_api")


def step(client, seconds):
    response = client.post(S + "/step", json={"seconds": seconds})
    assert response.status_code == 200, response.text


def running(client, seconds=4):
    assert client.post(M + "/start").status_code == 200
    step(client, seconds)


def autonomous(client):
    response = client.patch(I + "/mode", json={"mode": "autonomous"})
    assert response.status_code == 200, response.text


def fixture_app(handler=None, **settings):
    config = IntelligenceSettings(base_url="https://fixture.invalid", allow_autonomous=True, **settings)
    client = FixtureClient(config, handler or (lambda _, data: httpx.Response(200, json=fixture_prediction(data))))
    app = create_app(Settings(allow_legacy_unguarded_commands=True, intelligence=config), intelligence_client_factory=lambda: client)
    return TestClient(app), client


def test_unconfigured_and_mode_permission():
    with TestClient(create_app()) as client:
        assert client.get(I + "/status").json()["availability"] == "unconfigured"
        assert client.patch(I + "/mode", json={"mode": "autonomous"}).status_code == 403
        assert client.patch(I + "/mode", json={"mode": "monitoring_only", "url": "https://any.invalid"}).status_code == 422
        assert client.post(M + "/inference").json()["error"]["code"] == "service_unconfigured"


def test_closed_loop_monitor_first_and_no_hidden_data():
    def handler(_, data):
        serial = int(data["correlation"]["simulation_time"])
        return httpx.Response(200, json=fixture_prediction(data, command_id=f"cmd-{serial}"))
    api, fixture = fixture_app(handler, endpoint="/v1/predict")
    with api as client:
        assert client.get(I + "/mode").json()["mode"] == "monitoring_only"
        assert client.post(M + "/inference").json()["error"]["code"] == "ineligible_machine"
        running(client)
        no_action = client.post(M + "/inference").json()
        assert no_action["provenance"] == "test_fixture"
        assert no_action["intervention"]["reason"] == "monitoring_only"
        assert client.get(M).json()["observation"]["requested_load"] == .5
        autonomous(client)
        step(client, 1)
        active_payload = client.get(M + "/telemetry").json()["payload"]
        result = client.post(M + "/inference").json()
        assert result["intervention"]["outcome"] == "executed"
        assert result["intervention"]["applied_state"]["requested_load"] == .3
        assert client.get(M + "/telemetry").json()["payload"]["features"]["torque"] == 40
        step(client, 1)
        assert client.get(M + "/telemetry").json()["payload"]["features"]["torque"] == 30
        before = len(fixture.requests)
        assert client.get(M + "/predictions/latest").json() == result
        assert len(client.get(M + "/predictions").json()) == 2
        assert len(client.get(M + "/interventions").json()) == 2
        assert client.get(I + "/status").json()["availability"] == "available"
        assert len(fixture.requests) == before
        url, sent = fixture.requests[-1]
        assert str(url) == "https://fixture.invalid/v1/predict"
        assert set(sent) == {"schema_version", "correlation", "telemetry"}
        assert set(sent["telemetry"]) == {"schema_version", "machine_id", "simulation_time", "features"}
        assert set(sent["telemetry"]["features"]) == {
            "air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear", "product_type",
        }
        assert sent["telemetry"] == active_payload
    assert fixture.closed
    assert fixture._client.is_closed


@pytest.mark.parametrize("case,status,code", [
    ("timeout", 504, "service_timeout"),
    ("connection", 503, "service_unavailable"),
    ("redirect", 502, "upstream_http_error"),
    ("http_error", 502, "upstream_http_error"),
    ("oversized", 502, "invalid_response"),
    ("malformed", 502, "invalid_response"),
    ("version", 502, "unsupported_schema"),
    ("extra", 502, "invalid_response"),
    ("nonfinite", 502, "invalid_response"),
    ("wrong_type", 502, "invalid_response"),
    ("machine", 502, "correlation_mismatch"),
    ("sample", 502, "correlation_mismatch"),
    ("generation", 502, "correlation_mismatch"),
    ("request", 502, "correlation_mismatch"),
    ("parameters", 502, "invalid_response"),
    ("duplicate_result", 502, "invalid_response"),
    ("duplicate_parameter", 502, "invalid_response"),
    ("encoding", 502, "invalid_response"),
])
def test_upstream_rejections(case, status, code):
    def handler(request, data):
        if case == "timeout":
            raise httpx.ReadTimeout("fixture secret", request=request)
        if case == "connection":
            raise httpx.ConnectError("fixture secret", request=request)
        if case == "redirect":
            return httpx.Response(307, headers={"Location": "https://other.invalid"})
        if case == "http_error":
            return httpx.Response(500, text="fixture secret")
        if case == "oversized":
            return httpx.Response(200, content=b"x" * 65537)
        if case == "malformed":
            return httpx.Response(200, text="not JSON")
        prediction = fixture_prediction(data)
        if case == "duplicate_result":
            return httpx.Response(200, content='{"prediction_valid": false,' + json.dumps(prediction)[1:])
        if case == "duplicate_parameter":
            body = json.dumps(prediction).replace('"target_load": 0.3', '"target_load": 0.9, "target_load": 0.3')
            return httpx.Response(200, content=body)
        if case == "encoding":
            assert request.headers["accept-encoding"] == "identity"
            return httpx.Response(200, headers={"Content-Encoding": "unsupported"}, json=prediction)
        if case in {"machine", "sample", "generation", "request"}:
            prediction["correlation"][{
                "machine": "machine_id", "sample": "sample_id", "generation": "generation", "request": "request_id",
            }[case]] = "wrong"
        elif case == "parameters":
            prediction["intervention"]["parameters"]["unexpected"] = True
        elif case == "nonfinite":
            prediction["model_score"] = float("nan")
            return httpx.Response(200, content=json.dumps(prediction))
        else:
            prediction.update({
                "version": {"schema_version": "2.0.0"}, "extra": {"hidden_fault": True},
                "wrong_type": {"prediction_valid": 1},
            }[case])
        return httpx.Response(200, json=prediction)

    api, fixture = fixture_app(handler)
    with api as client:
        running(client)
        autonomous(client)
        response = client.post(M + "/inference")
        assert response.status_code == status
        assert response.json()["error"]["code"] == code
        assert "fixture secret" not in response.text
        assert client.get(I + "/status").json()["last_error"] == code
        assert client.get(I + "/status").json()["availability"] == "degraded"
        assert client.get(M + "/predictions/latest").json() is None
        assert client.get(M).json()["observation"]["requested_load"] == .5
        assert len(fixture.requests) == 1


@pytest.mark.parametrize("command,parameters,changes,seconds,reason", [
    ("REDUCE_LOAD", {"target_load": .3}, {"prediction_valid": False}, 4, "invalid_prediction"),
    ("REDUCE_LOAD", {"target_load": .05}, {}, 4, "outside_control_envelope"),
    ("REDUCE_LOAD", {"target_load": .6}, {}, 4, "outside_control_envelope"),
    ("ADJUST_SPEED", {"target_rpm": 1100}, {}, 4, "outside_control_envelope"),
    ("ADJUST_SPEED", {"target_rpm": 1600}, {}, 4, "outside_control_envelope"),
    ("REDUCE_LOAD", {"target_load": .3}, {}, 2, "dataset_compatibility_warning"),
    ("START_MAINTENANCE", {"reason": "inspection", "kind": "GENERAL_RECOVERY", "duration_seconds": 2},
     {}, 4, "requires_manual_stopped_machine_workflow"),
    ("REPLACE_TOOL", {"reason": "wear", "duration_seconds": 2}, {}, 4, "requires_manual_stopped_machine_workflow"),
    ("RESUME_OPERATION", {"target_load": .5, "target_rpm": 1500}, {}, 4, "requires_manual_stopped_machine_workflow"),
])
def test_command_safety(command, parameters, changes, seconds, reason):
    api, _ = fixture_app(lambda _, data: httpx.Response(
        200, json=fixture_prediction(data, command, parameters, **changes)
    ))
    with api as client:
        running(client, seconds)
        autonomous(client)
        before = client.get(M).json()
        record = client.post(M + "/inference").json()["intervention"]
        assert record["reason"] == reason and not record["authorized"]
        assert client.get(M).json() == before


@pytest.mark.parametrize("command,parameters,outcome", [
    ("CONTINUE", {}, "recorded"),
    ("WARN", {"reason": "inspect spindle", "severity": "warning"}, "recorded"),
    ("ADJUST_SPEED", {"target_rpm": 1300}, "executed"),
    ("CONTROLLED_SHUTDOWN", {"reason": "review"}, "executed"),
])
def test_supported_commands(command, parameters, outcome):
    api, _ = fixture_app(lambda _, data: httpx.Response(
        200, json=fixture_prediction(data, command, parameters)
    ))
    with api as client:
        running(client)
        autonomous(client)
        result = client.post(M + "/inference").json()["intervention"]
        assert result["authorized"] and result["outcome"] == outcome
        if command == "ADJUST_SPEED":
            assert result["applied_state"]["commanded_rpm"] == 1300
        elif command == "CONTROLLED_SHUTDOWN":
            assert result["applied_state"]["lifecycle"] == "STOPPING"
        else:
            assert result["applied_state"] is None


def test_duplicate_survives_history_eviction_and_ledger_fails_closed():
    ids = iter(("first", "second", "first", "third"))
    api, _ = fixture_app(lambda _, data: httpx.Response(
        200, json=fixture_prediction(data, command="CONTINUE", parameters={}, command_id=next(ids))
    ), history_limit=1, command_limit=2)
    with api as client:
        running(client)
        autonomous(client)
        for expected in ("no_change_requested", "no_change_requested", "duplicate_command", "command_ledger_full"):
            assert client.post(M + "/inference").json()["intervention"]["reason"] == expected
        assert len(client.get(M + "/interventions").json()) == 1
        assert len(client.get(M + "/predictions").json()) == 1


@pytest.mark.parametrize("change,expected", [
    ("reset", "stale_response"), ("step", "stale_response"), ("controls", "stale_response"),
    ("stop_and_maintenance", "stale_response"), ("mode_round_trip", "mode_changed"),
    ("independent_failure", "stale_response"),
])
def test_concurrent_changes_do_not_wait_for_http_or_apply_stale_command(change, expected):
    entered, release = Event(), Event()
    def handler(_, data):
        entered.set()
        assert release.wait(5)
        return httpx.Response(200, json=fixture_prediction(data))
    api, _ = fixture_app(handler)
    with api as client, ThreadPoolExecutor(max_workers=1) as pool:
        running(client)
        autonomous(client)
        pending = pool.submit(client.post, M + "/inference")
        try:
            assert entered.wait(3)
            if change == "reset":
                assert client.post(S + "/reset").status_code == 200
                running(client)  # same machine and simulation timestamp, different generation
            elif change == "step":
                step(client, 1)
            elif change == "controls":
                assert client.patch(M + "/controls", json={"load": .65}).status_code == 200
            elif change == "stop_and_maintenance":
                assert client.post(M + "/stop").status_code == 200
                step(client, 20)
                assert client.post(M + "/maintenance", json={"kind": "GENERAL_RECOVERY", "duration_seconds": 5}).status_code == 200
            elif change == "independent_failure":
                for _ in range(6):
                    step(client, 60)
                assert client.get(M).json()["observation"]["lifecycle"] == "FAILED"
            else:
                assert client.patch(I + "/mode", json={"mode": "monitoring_only"}).status_code == 200
                autonomous(client)
            before = client.get(M).json()
        finally:
            release.set()
        record = pending.result(timeout=5).json()
        assert record["intervention"]["reason"] == expected
        assert client.get(M).json() == before
        if change == "reset":
            assert client.get(M + "/predictions/latest").json() is None


def test_atomic_execution_failure(monkeypatch):
    def reject(machine, load):
        machine._load = load
        raise ValueError("candidate failed")
    api, _ = fixture_app()
    with api as client:
        running(client)
        autonomous(client)
        before = client.get(M).json()
        monkeypatch.setattr(FaultMachine, "set_load", reject)
        result = client.post(M + "/inference").json()["intervention"]
        assert result["outcome"] == "failed" and result["reason"] == "command_conflict"
        assert client.get(M).json() == before


def test_stale_cached_sample_after_manual_command_is_not_sent():
    api, fixture = fixture_app()
    with api as client:
        running(client)
        assert client.patch(M + "/controls", json={"load": .6}).status_code == 200
        assert client.post(M + "/inference").json()["error"]["code"] == "stale_telemetry"
        assert not fixture.requests


def test_expired_command_and_wall_clock_freshness(monkeypatch):
    def expired(_, data):
        prediction = fixture_prediction(data)
        prediction["intervention"].update(issued_at=0, expires_at=1)
        return httpx.Response(200, json=prediction)
    api, _ = fixture_app(expired)
    with api as client:
        running(client)
        autonomous(client)
        assert client.post(M + "/inference").json()["intervention"]["reason"] == "command_outside_validity_window"
        ticks = iter((0, 10))
        monkeypatch.setattr("backend.intelligence.service.monotonic", lambda: next(ticks))
        assert client.post(M + "/inference").json()["disposition"] == "stale_response"


@pytest.mark.parametrize("settings", [
    {"base_url": "file:///predict"}, {"base_url": "https://user:secret@fixture.invalid"},
    {"endpoint": "//another.invalid/predict"}, {"endpoint": "/../predict"},
    {"min_rpm": 2000, "max_rpm": 1500}, {"timeout": float("inf")},
])
def test_operator_configuration_validation(settings):
    with pytest.raises(ValidationError):
        IntelligenceSettings(**settings)


def test_parallel_responses_can_only_apply_one_intervention():
    from threading import Barrier
    barrier = Barrier(2)
    def handler(_, data):
        barrier.wait(4)
        return httpx.Response(200, json=fixture_prediction(data))
    api, _ = fixture_app(handler)
    with api as client, ThreadPoolExecutor(max_workers=2) as pool:
        running(client)
        autonomous(client)
        first = pool.submit(client.post, M + "/inference")
        second = pool.submit(client.post, M + "/inference")
        records = [request.result(timeout=5).json()["intervention"] for request in (first, second)]
        assert {record["reason"] for record in records} == {"simulator_command_committed", "duplicate_command"}
        assert client.get(M).json()["observation"]["requested_load"] == .3


def test_reset_replaces_latest_generation_and_zero_step_preserves_sample():
    api, _ = fixture_app()
    with api as client:
        running(client)
        first = client.post(M + "/inference").json()["prediction"]["correlation"]
        step(client, 0)
        assert client.post(M + "/inference").json()["prediction"]["correlation"]["sample_id"] == first["sample_id"]
        assert client.post(S + "/reset").status_code == 200
        assert client.get(M + "/predictions/latest").json() is None
        running(client)
        second = client.post(M + "/inference").json()["prediction"]["correlation"]
        assert second["simulation_time"] == first["simulation_time"]
        assert second["generation"] != first["generation"]
        assert second["sample_id"] != first["sample_id"]


@pytest.mark.parametrize("availability", ["unconfigured", "timeout"])
def test_independent_shutdown_survives_intelligence_outage(availability):
    def timeout(request, _):
        raise httpx.ReadTimeout("fixture timeout", request=request)

    api = TestClient(create_app()) if availability == "unconfigured" else fixture_app(timeout)[0]
    with api as client:
        running(client)
        if availability == "timeout":
            autonomous(client)
        response = client.post(M + "/inference")
        assert response.status_code == (503 if availability == "unconfigured" else 504)
        for _ in range(6):
            step(client, 60)
        assert client.get(M).json()["observation"]["lifecycle"] == "FAILED"
        assert client.get(M + "/predictions").json() == []
        assert client.post(M + "/start").status_code == 409
