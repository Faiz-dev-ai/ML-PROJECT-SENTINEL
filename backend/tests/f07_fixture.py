"""Synthetic intelligence responses for tests and the local test demonstration."""
import json

import httpx

from backend.intelligence.client import HTTPIntelligenceClient


def fixture_prediction(request, command="REDUCE_LOAD", parameters=None, command_id="fixture-command", **changes):
    timestamp = request["correlation"]["simulation_time"]
    return {
        "schema_version": "1.0.0",
        "correlation": request["correlation"].copy(),
        "prediction_valid": True,
        "predicted_class": "failure",
        "model_score": .82,
        "anomaly_detected": False,
        "anomaly_score": None,
        "risk_level": "high",
        "contributing_features": ["torque"],
        "model_version": "TEST-FIXTURE",
        "intervention": {
            "command_id": command_id,
            "issued_at": timestamp,
            "expires_at": timestamp + 1,
            "command": command,
            "parameters": {"target_load": .3} if parameters is None else parameters,
        },
        **changes,
    }


class FixtureClient(HTTPIntelligenceClient):
    provenance = "test_fixture"

    def __init__(self, settings, handler):
        self.requests = []
        self.closed = False

        def transport(request):
            data = json.loads(request.content)
            self.requests.append((request.url, data))
            return handler(request, data)

        super().__init__(settings, transport=httpx.MockTransport(transport))

    def close(self):
        super().close()
        self.closed = True
