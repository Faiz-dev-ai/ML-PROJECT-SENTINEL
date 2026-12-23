from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import httpx
from fastapi.testclient import TestClient
import pytest

from backend.api.dependencies import GENERATION_HEADER
from backend.config import IntelligenceSettings, Settings
from backend.main import create_app
from backend.tests.f07_fixture import FixtureClient, fixture_prediction

BASE = "/api/v1"
MACHINE = BASE + "/machines/machine_001"


@pytest.fixture
def guarded():
    app = create_app(Settings(machine_count=1))
    with TestClient(app) as client:
        yield app, client


def generation(client):
    return client.get(BASE + "/scheduler").json()["generation"]


def command(client, method, path, expected, body=None):
    return client.request(method, path, headers={GENERATION_HEADER: expected}, json=body)


def test_strict_precondition_and_cors(guarded):
    _, client = guarded
    path = MACHINE + "/controls"
    current = generation(client)
    before = client.get(MACHINE).json()
    assert client.patch(path, json={"load": .75}).status_code == 428
    for headers in (
        {GENERATION_HEADER: "*"},
        {GENERATION_HEADER: current.upper()},
        {GENERATION_HEADER: current + ", " + current},
        [(GENERATION_HEADER, current), (GENERATION_HEADER, current)],
    ):
        response = client.patch(path, json={"load": .75}, headers=headers)
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_generation"
    assert client.get(MACHINE).json() == before
    preflight = client.options(path, headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "PATCH",
        "Access-Control-Request-Headers": GENERATION_HEADER,
    })
    assert preflight.status_code == 200
    response = command(client, "PATCH", path, current, {"load": .75, "rpm": 1700})
    assert response.status_code == 200
    assert response.json()["observation"]["requested_load"] == .75


@pytest.mark.parametrize(("method", "path", "body"), [
    ("PATCH", MACHINE + "/controls", {"load": .75}),
    ("PATCH", MACHINE + "/controls", {"rpm": 1700}),
    ("POST", MACHINE + "/start", None),
    ("POST", MACHINE + "/stop", None),
    ("POST", MACHINE + "/faults", {"fault_id": "stale", "kind": "TOOL", "severity": .4, "injection_time": 0}),
    ("POST", MACHINE + "/maintenance", {"kind": "REPLACE_TOOL", "duration_seconds": 3}),
    ("POST", MACHINE + "/inference", None),
    ("PATCH", BASE + "/intelligence/mode", {"mode": "monitoring_only"}),
    ("POST", BASE + "/simulation/step", {"seconds": 2}),
    ("POST", BASE + "/simulation/reset", None),
    ("POST", BASE + "/scheduler/play", None),
    ("POST", BASE + "/scheduler/pause", None),
    ("POST", BASE + "/scheduler/resume", None),
    ("PATCH", BASE + "/scheduler", {"speed": 5, "inference_enabled": True}),
])
def test_rejects_delayed_commands_after_reset(guarded, method, path, body):
    app, client = guarded
    simulation = app.state.simulation
    earlier = generation(client)
    assert command(client, "POST", BASE + "/simulation/reset", earlier).status_code == 200
    current = generation(client)
    assert current != earlier
    # Make Stop otherwise legal, so its rejection specifically protects a running machine.
    if path.endswith("/stop"):
        assert command(client, "POST", MACHINE + "/start", current).status_code == 200
    before = (simulation.fault_snapshot("machine_001"), simulation.history.cursor(),
              app.state.playback.status(), app.state.intelligence.status())
    response = command(client, method, path, earlier, body)
    assert response.status_code == 412
    assert response.json()["error"]["code"] == "stale_generation"
    assert before == (simulation.fault_snapshot("machine_001"), simulation.history.cursor(),
                      app.state.playback.status(), app.state.intelligence.status())


def test_reset_and_waiting_mutation_share_the_same_lock(guarded, monkeypatch):
    app, client = guarded
    original = app.state.simulation.history.add_generation
    in_reset = Event()
    release = Event()
    command_sent = Event()

    def hold_reset(value, reason):
        in_reset.set()
        assert release.wait(5)
        return original(value, reason)

    monkeypatch.setattr(app.state.simulation.history, "add_generation", hold_reset)
    older = generation(client)

    def delayed_controls():
        command_sent.set()
        return command(client, "PATCH", MACHINE + "/controls", older, {"load": .8, "rpm": 1700})

    with ThreadPoolExecutor(max_workers=2) as pool:
        reset = pool.submit(command, client, "POST", BASE + "/simulation/reset", older)
        try:
            assert in_reset.wait(5)
            delayed = pool.submit(delayed_controls)
            assert command_sent.wait(5)
        finally:
            release.set()
        assert reset.result(timeout=5).status_code == 200
        assert delayed.result(timeout=5).status_code == 412
    state = client.get(MACHINE).json()["observation"]
    assert (state["requested_load"], state["commanded_rpm"]) == (.5, 1500)


def test_concurrent_resets_allow_one_commit(guarded):
    app, client = guarded
    earlier = generation(client)
    barrier = Barrier(2, timeout=5)

    def reset():
        barrier.wait()
        return command(client, "POST", BASE + "/simulation/reset", earlier).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: reset(), range(2))) == [200, 412]
    store = app.state.simulation.history
    assert len(store.generations(store.run_id, 0, 10)) == 2


def test_legacy_opt_in_allows_only_missing_headers_to_bypass_comparison():
    with TestClient(create_app(Settings(allow_legacy_unguarded_commands=True))) as client:
        assert client.patch(MACHINE + "/controls", json={"load": .8}).status_code == 200
        assert command(client, "PATCH", MACHINE + "/controls", "a" * 32, {"load": .7}).status_code == 412


def test_guarded_inference_releases_the_lock_and_retains_f07_freshness():
    started, release = Event(), Event()

    def upstream(_, data):
        started.set()
        assert release.wait(5)
        return httpx.Response(200, json=fixture_prediction(data))

    config = IntelligenceSettings(base_url="https://fixture.invalid")
    fixture = FixtureClient(config, upstream)
    app = create_app(Settings(intelligence=config), intelligence_client_factory=lambda: fixture)
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as pool:
        previous = generation(client)
        assert command(client, "POST", MACHINE + "/start", previous).status_code == 200
        assert command(client, "POST", BASE + "/simulation/step", previous, {"seconds": 4}).status_code == 200
        pending = pool.submit(command, client, "POST", MACHINE + "/inference", previous)
        try:
            assert started.wait(5)
            reset = pool.submit(command, client, "POST", BASE + "/simulation/reset", previous)
            assert reset.result(timeout=3).status_code == 200
        finally:
            release.set()
        record = pending.result(timeout=5).json()
        assert record["disposition"] == "stale_response"
        assert record["intervention"]["reason"] == "stale_response"
        assert client.get(MACHINE).json()["observation"]["requested_load"] == .5
        assert command(client, "POST", MACHINE + "/inference", previous).status_code == 412
        assert len(fixture.requests) == 1
