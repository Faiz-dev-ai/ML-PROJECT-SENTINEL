import pytest


@pytest.fixture(autouse=True)
def isolate_test_history(monkeypatch):
    """Application factories in existing tests use a disposable database."""
    monkeypatch.setenv("SENTINEL_HISTORY_DATABASE", ":memory:")
    monkeypatch.setenv("SENTINEL_EXPERIMENT_DATABASE", ":memory:")


@pytest.fixture
def legacy_local_api(monkeypatch):
    """Run historical clients without requiring a header on their requests."""
    monkeypatch.setenv("SENTINEL_ALLOW_LEGACY_UNGUARDED_COMMANDS", "true")
