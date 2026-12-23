from typing import Annotated

from fastapi import APIRouter, Depends, Request

from backend.api.dependencies import Generation
from backend.intelligence.schemas import (
    IntegrationStatus, InterventionRecord, ModeRequest, PredictionRecord,
)
from backend.intelligence.service import IntegrationService
from backend.schemas import Identifier
from backend.services.simulation import ServiceError


def integration(request: Request) -> IntegrationService:
    instance = getattr(request.app.state, "intelligence", None)
    if instance is None:
        raise ServiceError(503, "unavailable", "Application lifespan is not active")
    return instance


Integration = Annotated[IntegrationService, Depends(integration)]
router = APIRouter(prefix="/api/v1", tags=["intelligence"])


@router.get("/intelligence/status", response_model=IntegrationStatus)
def status(service: Integration):
    """Return last observed service availability without probing the upstream."""
    return service.status()


@router.get("/intelligence/mode", response_model=IntegrationStatus)
def mode(service: Integration):
    return service.status()


@router.patch("/intelligence/mode", response_model=IntegrationStatus)
def set_mode(body: ModeRequest, service: Integration, generation: Generation):
    """Select monitoring or explicitly permitted autonomous execution."""
    return service.set_mode(body.mode, generation=generation)


@router.post("/machines/{machine_id}/inference", response_model=PredictionRecord)
def infer(machine_id: Identifier, service: Integration, generation: Generation):
    """Run one external inference and conditionally execute its command."""
    return service.infer(machine_id, generation=generation)


@router.get("/machines/{machine_id}/predictions/latest", response_model=PredictionRecord | None)
def latest(machine_id: Identifier, service: Integration):
    """Return the latest current-generation prediction or null."""
    return service.latest(machine_id)


@router.get("/machines/{machine_id}/predictions", response_model=list[PredictionRecord])
def predictions(machine_id: Identifier, service: Integration):
    """Return recent prediction records, including stale responses."""
    return service.predictions(machine_id)


@router.get("/machines/{machine_id}/interventions", response_model=list[InterventionRecord])
def interventions(machine_id: Identifier, service: Integration):
    """Return recent requested commands and actual outcomes."""
    return service.interventions(machine_id)
