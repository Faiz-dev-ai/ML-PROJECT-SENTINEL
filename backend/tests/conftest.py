import pytest


@pytest.fixture(autouse=True)
def isolate_test_history(monkeypatch):
    """Application factories in existing tests use a disposable database."""
    monkeypatch.setenv("SENTINEL_HISTORY_DATABASE", ":memory:")
