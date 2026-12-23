"""Local operator experiment API. This router never exports data to intelligence."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from backend.experiments.metrics import summarize_batch
from backend.experiments.plans import (
    ExperimentRequest, MAX_ACTIVE, MAX_HORIZON, MAX_MACHINES, MAX_STEPS, MAX_TRIALS, MAX_WORK, presets,
)
from backend.experiments.runner import ExperimentRunner
from backend.schemas import Identifier
from backend.services.simulation import ServiceError


def runner(request: Request):
    instance = getattr(request.app.state, "experiments", None)
    if instance is None:
        raise ServiceError(503, "experiments_unavailable", "Experiments are unavailable")
    return instance


Runner = Annotated[ExperimentRunner, Depends(runner)]
router = APIRouter(prefix="/api/v1/experiments", tags=["experiments"])


@router.get("/scenarios")
def scenarios(service: Runner):
    if service.revision is None:
        raise ServiceError(503, "source_revision_unavailable", "Configure SENTINEL_EXPERIMENT_SOURCE_REVISION")
    return {
        "source_revision": service.revision,
        "source_dirty": service.source_dirty,
        "limits": {"trials": MAX_TRIALS, "machines": MAX_MACHINES, "steps": MAX_STEPS,
                   "horizon_seconds": MAX_HORIZON, "active": MAX_ACTIVE, "work": MAX_WORK},
        "arms": [
            {"id": "baseline", "available": True},
            {"id": "weighted_random_forest", "available": False},
            {"id": "weighted_xgboost", "available": False},
        ],
        "scenarios": [scenario.model_dump(mode="json") for scenario in presets(service.revision)],
    }


@router.post("/validate")
def validate(body: ExperimentRequest, service: Runner):
    return {"plans": service.validate(body)}


@router.post("", status_code=201)
def create(body: ExperimentRequest, service: Runner):
    return service.create(body)


@router.get("")
def previous(service: Runner, before: Annotated[int | None, Query(ge=1, le=2**63-1)] = None,
             limit: Annotated[int, Query(ge=1, le=50)] = 25):
    return service.store.list(before, limit)


@router.get("/{experiment_id}")
def progress(experiment_id: Identifier, service: Runner):
    return service.store.get(experiment_id)


@router.post("/{experiment_id}/start", status_code=202)
def start(experiment_id: Identifier, service: Runner):
    return service.start(experiment_id)


@router.post("/{experiment_id}/cancel", status_code=202)
def cancel(experiment_id: Identifier, service: Runner):
    return service.cancel(experiment_id)


@router.get("/{experiment_id}/summary")
def summary(experiment_id: Identifier, service: Runner):
    details = service.store.get(experiment_id)
    return summarize_batch(details["trials"], details["stopping"])


@router.get("/{experiment_id}/trials/{trial_id}")
def trial(experiment_id: Identifier, trial_id: Identifier, service: Runner):
    return service.store.trial(experiment_id, trial_id)


@router.get("/{experiment_id}/trials/{trial_id}/events")
def events(experiment_id: Identifier, trial_id: Identifier, service: Runner,
           after: Annotated[int, Query(ge=0, le=2**63-1)] = 0, limit: Annotated[int, Query(ge=1, le=200)] = 100):
    return service.store.events(experiment_id, trial_id, after, limit)
