"""HTTP adapter for a server-configured intelligence service."""
import json
from typing import Protocol

import httpx
from pydantic import ValidationError

from backend.config import IntelligenceSettings
from .schemas import InferenceRequest, Prediction, Provenance


def _unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


class IntelligenceError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class IntelligenceClient(Protocol):
    provenance: Provenance

    def predict(self, request: InferenceRequest) -> Prediction: ...
    def close(self) -> None: ...


class HTTPIntelligenceClient:
    provenance: Provenance = "external_service"

    def __init__(self, settings: IntelligenceSettings, *, transport=None):
        if settings.base_url is None:
            raise ValueError("A service origin is required")
        self._endpoint = settings.endpoint
        self._client = httpx.Client(
            base_url=settings.base_url, timeout=settings.timeout, follow_redirects=False,
            trust_env=False, transport=transport, headers={"Accept-Encoding": "identity"},
            limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
        )

    def predict(self, request: InferenceRequest) -> Prediction:
        request = InferenceRequest.model_validate(request)
        try:
            with self._client.stream("POST", self._endpoint, json=request.model_dump(mode="json")) as response:
                response.raise_for_status()
                if response.headers.get("Content-Encoding", "identity").strip().lower() != "identity":
                    raise IntelligenceError(502, "invalid_response", "Unsupported prediction content encoding")
                body = bytearray()
                for chunk in response.iter_bytes(chunk_size=16384):
                    if len(body) + len(chunk) > 65536:
                        raise IntelligenceError(502, "invalid_response", "Prediction response is too large")
                    body.extend(chunk)
        except httpx.TimeoutException as error:
            raise IntelligenceError(504, "service_timeout", "Intelligence request timed out") from error
        except httpx.HTTPStatusError as error:
            raise IntelligenceError(502, "upstream_http_error", "Intelligence service rejected the request") from error
        except httpx.RequestError as error:
            raise IntelligenceError(503, "service_unavailable", "Intelligence service is unavailable") from error

        try:
            # Pydantic accepts repeated object keys. Check for ambiguity before
            # its strict JSON validation, which also preserves JSON array handling.
            json.loads(body.decode("utf-8"), object_pairs_hook=_unique_members)
        except (ValueError, RecursionError) as error:
            raise IntelligenceError(502, "invalid_response", "Prediction response has invalid JSON") from error

        try:
            return Prediction.model_validate_json(body)
        except ValidationError as error:
            if any(item["loc"] == ("schema_version",) and item["type"] == "literal_error"
                   for item in error.errors(include_input=False)):
                raise IntelligenceError(502, "unsupported_schema", "Unsupported prediction schema") from error
            raise IntelligenceError(502, "invalid_response", "Prediction response failed validation") from error

    def close(self) -> None:
        self._client.close()
