from fastapi import Request
from backend.services.simulation import ServiceError


def service(request: Request):
    instance = getattr(request.app.state, "simulation", None)
    if instance is None:
        raise ServiceError(503, "unavailable", "Application lifespan is not active")
    return instance
