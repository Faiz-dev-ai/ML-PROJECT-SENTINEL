from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from backend.main import create_app
from backend.config import Settings
from backend.services.simulation import SimulationService, ServiceError

M = "/api/v1/machines/machine_001"
S = "/api/v1/simulation"


pytestmark = pytest.mark.usefixtures("legacy_local_api")


@pytest.fixture
def client():
    with TestClient(create_app()) as client:
        yield client


def test_lifespan_and_independent_instances():
    app = create_app()
    with TestClient(app) as first, TestClient(create_app()) as second:
        service = app.state.simulation
        assert first.get("/health").json() == {"status": "ok"}
        first.post(M + "/start")
        assert second.get(M).json()["observation"]["lifecycle"] == "OFFLINE"
    assert app.state.simulation is None
    with pytest.raises(ServiceError):
        service.read()


def test_listing_and_unknown_machine(client):
    machines = client.get("/api/v1/machines").json()
    assert len(machines) == 2
    assert machines[0] == client.get(M).json()
    response = client.get("/api/v1/machines/unknown")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unknown_machine"


def test_commands_step_and_telemetry(client):
    assert client.post(M + "/start").status_code == 200
    assert client.post(M + "/start").status_code == 409
    assert client.patch(M + "/controls", json={"load": .6, "rpm": 1600}).status_code == 200
    response = client.post(S + "/step", json={"seconds": 2})
    assert response.status_code == 200
    assert response.json()["simulation_time"] == 2
    telemetry = client.get(M + "/telemetry").json()
    assert telemetry["payload"]["features"]["tool_wear"] == 3
    assert telemetry["payload"]["features"]["torque"] == 45
    assert telemetry["inference"]["eligible"]
    assert set(telemetry["payload"]["features"]) == {
        "air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear", "product_type",
    }
    assert client.post(M + "/stop").json()["observation"]["lifecycle"] == "STOPPING"
    before = client.get(S).json()
    assert client.patch(M + "/controls", json={"load": .2}).status_code == 409
    assert client.get(S).json() == before


@pytest.mark.parametrize("body", [
    {}, {"load": None}, {"load": True}, {"load": "0.5"}, {"load": -1},
    {"load": 1.1}, {"rpm": -1}, {"rpm": "nan"}, {"load": .5, "unexpected": 1},
])
def test_invalid_controls(client, body):
    before = client.get(S).json()
    response = client.patch(M + "/controls", json=body)
    assert response.status_code == 422
    assert set(response.json()) == {"error"}
    assert client.get(S).json() == before


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "true", '"2"', "-1"])
def test_invalid_step_numbers(client, value):
    response = client.post(S + "/step", content='{"seconds":' + value + '}',
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert client.get(S).json()["simulation_time"] == 0


def test_atomic_controls(client):
    client.post(M + "/start")
    before = client.get(M).json()
    assert client.patch(M + "/controls", json={"load": .9, "rpm": 0}).status_code == 409
    assert client.get(M).json() == before


def test_read_only_and_cache_cadence(client):
    service = client.app.state.simulation
    before_cache = service._telemetry._last_sample.copy()
    initial = client.get(M + "/telemetry").json()
    for _ in range(4):
        assert client.get(M + "/telemetry").json() == initial
        client.get(M)
    assert service._telemetry._last_sample == before_cache
    client.post(M + "/start")
    client.post(S + "/step", json={"seconds": .5})
    cached = client.get(M + "/telemetry").json()
    assert cached["simulation_time"] == .5
    assert cached["payload"]["simulation_time"] == 0
    client.post(S + "/step", json={"seconds": 2})
    assert client.get(M + "/telemetry").json()["payload"]["simulation_time"] == 2.5


def test_fault_injection_and_maintenance(client):
    body = {"fault_id": "overload", "kind": "OVERLOAD", "severity": .5, "injection_time": 0}
    assert client.post(M + "/faults", json=body).status_code == 200
    assert client.post(M + "/faults", json=body).status_code == 409
    client.post(M + "/start")
    client.post(S + "/step", json={"seconds": 2})
    assert client.get(M + "/telemetry").json()["payload"]["features"]["torque"] > 40
    assert client.post(M + "/maintenance", json={"kind": "REPAIR_MECHANICAL", "duration_seconds": 2}).status_code == 409
    client.post(M + "/stop")
    client.post(S + "/step", json={"seconds": 20})
    assert client.post(M + "/maintenance", json={"kind": "REPAIR_MECHANICAL", "duration_seconds": 2}).status_code == 200
    client.post(S + "/step", json={"seconds": 2})
    assert client.get(M).json()["observation"]["lifecycle"] == "OFFLINE"


def test_reset_replays_sensors_and_machine(client):
    initial = client.get(S).json()
    initial_telemetry = client.get(M + "/telemetry").json()
    client.post(M + "/start")
    client.post(S + "/step", json={"seconds": 3})
    first = client.get(M + "/telemetry").json()
    assert client.post(S + "/reset").json() == initial
    assert client.get(M + "/telemetry").json() == initial_telemetry
    client.post(M + "/start")
    client.post(S + "/step", json={"seconds": 3})
    assert client.get(M + "/telemetry").json() == first


def test_concurrent_commands(client):
    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(lambda _: client.post(M + "/start").status_code, range(4)))
    assert sorted(codes) == [200, 409, 409, 409]
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: client.post(S + "/step", json={"seconds": 1}), range(8)))
    assert all(response.status_code == 200 for response in responses)
    assert client.get(S).json()["simulation_time"] == 8


def test_internal_failure_rolls_back(monkeypatch):
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        before = client.get(S).json()
        cached = client.get(M + "/telemetry").json()
        def fail(*args):
            raise RuntimeError("sensitive implementation detail")
        monkeypatch.setattr(SimulationService, "_sample", fail)
        response = client.post(S + "/step", json={"seconds": 2})
        assert response.status_code == 500
        assert response.json() == {"error": {"code": "internal_error", "message": "Simulation operation failed"}}
        assert client.get(S).json() == before
        assert client.get(M + "/telemetry").json() == cached


def test_numerical_rejection_is_atomic(client, monkeypatch):
    from simulation.faults.fault_engine import FaultMachine
    original = FaultMachine._preview
    before = client.get(S).json()
    def reject_second(machine, seconds):
        if machine.machine_id == "machine_002":
            raise ValueError("unsupported time step")
        return original(machine, seconds)
    monkeypatch.setattr(FaultMachine, "_preview", reject_second)
    response = client.post(S + "/step", json={"seconds": 2})
    assert response.status_code == 422
    assert client.get(S).json() == before


def test_openapi_and_cors(client):
    assert "/api/v1/machines/{machine_id}/faults" in client.get("/openapi.json").json()["paths"]
    for origin, allowed in (("http://localhost:5173", True), ("https://untrusted.example", False)):
        response = client.options(M, headers={"Origin": origin, "Access-Control-Request-Method": "PATCH"})
        assert ("access-control-allow-origin" in response.headers) == allowed
    assert client.put(M).status_code == 405


def test_step_limit(client):
    assert client.post(S + "/step", json={"seconds": 61}).status_code == 422
    assert client.get(S).json()["simulation_time"] == 0


def test_method_not_allowed_preserves_allow_header(client):
    response = client.put(M)
    assert response.status_code == 405
    assert response.headers["allow"] == "GET"
    assert response.json()["error"]["code"] == "http_error"


def test_malformed_cors_configuration(monkeypatch):
    monkeypatch.setenv("SENTINEL_CORS_ORIGINS", '{"http://localhost:5173": true}')
    with pytest.raises(ValidationError):
        Settings.from_env()
    with pytest.raises(ValidationError):
        Settings(cors_origins=("http://@localhost:5173",))


def test_response_construction_failure_is_internal_and_atomic(monkeypatch):
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        before = client.get(M).json()
        with monkeypatch.context() as patch:
            def fail(_machine):
                raise ValueError("invalid response")
            patch.setattr(SimulationService, "_view", staticmethod(fail))
            response = client.post(M + "/start")
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "internal_error"
        assert client.get(M).json() == before


def test_cached_eligibility_survives_stop_until_next_sample(client):
    client.post(M + "/start")
    client.post(S + "/step", json={"seconds": 2})
    active = client.get(M + "/telemetry").json()
    assert active["inference"]["eligible"]
    client.post(M + "/stop")
    assert client.get(M + "/telemetry").json() == active
    client.post(S + "/step", json={"seconds": 1})
    stopping = client.get(M + "/telemetry").json()
    assert stopping["payload"]["simulation_time"] == 3
    assert not stopping["inference"]["eligible"]
