import re
from typing import Annotated

from fastapi import Depends, Header, Request
from backend.services.simulation import ServiceError


def service(request: Request):
    instance = getattr(request.app.state, "simulation", None)
    if instance is None:
        raise ServiceError(503, "unavailable", "Application lifespan is not active")
    return instance


GENERATION_HEADER = "X-Simulation-Generation"


def command_generation(
    values: Annotated[list[str] | None, Header(alias=GENERATION_HEADER)] = None,
) -> str | None:
    """Parse one opaque generation token. Compare it only under the mutation lock."""
    if values is None:
        return None
    if len(values) != 1 or re.fullmatch(r"[0-9a-f]{32}", values[0]) is None:
        raise ServiceError(400, "invalid_generation", "Supply one 32-character lowercase generation token")
    return values[0]


Generation = Annotated[str | None, Depends(command_generation)]
