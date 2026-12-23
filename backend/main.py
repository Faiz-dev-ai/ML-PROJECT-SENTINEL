from collections.abc import Callable
from contextlib import asynccontextmanager
import asyncio
import logging
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException
from backend.api.dependencies import GENERATION_HEADER
from backend.config import Settings
from backend.api.routes import router
from backend.api.experiments import router as experiment_router
from backend.experiments.runner import ExperimentRunner
from backend.experiments.store import ExperimentStorageError
from backend.api.intelligence import router as intelligence_router
from backend.api.realtime import router as realtime_router
from backend.intelligence.client import HTTPIntelligenceClient, IntelligenceClient
from backend.intelligence.service import IntegrationService
from backend.schemas import ErrorResponse
from backend.services.simulation import SimulationService, ServiceError
from backend.realtime.history import HistoryError, HistoryStore
from backend.realtime.playback import Playback


def create_app(
    settings: Settings | None = None, *,
    intelligence_client_factory: Callable[[], IntelligenceClient] | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        experiments = app.state.experiments = ExperimentRunner(
            settings.experiment_database, settings.experiment_source_revision,
            interactive_database=settings.history_database,
        )
        try:
            async with interactive_lifespan(app):
                yield
        finally:
            app.state.experiments = None
            await asyncio.to_thread(experiments.close)

    @asynccontextmanager
    async def interactive_lifespan(app):
        history = HistoryStore(settings.history_database)
        try:
            simulation = app.state.simulation = SimulationService(settings, history)
            try:
                client = None
                if intelligence_client_factory is not None:
                    client = intelligence_client_factory()
                elif settings.intelligence.base_url is not None:
                    client = HTTPIntelligenceClient(settings.intelligence)
                integration = app.state.intelligence = IntegrationService(simulation, settings.intelligence, client)
                try:
                    player = app.state.playback = Playback(simulation, integration, settings)
                    try:
                        yield
                    finally:
                        app.state.playback = None
                        await player.close()
                finally:
                    app.state.intelligence = None
                    integration.close()
            finally:
                simulation.close()
                app.state.simulation = None
        finally:
            history.close()

    app = FastAPI(title="SENTINEL development API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PATCH"], allow_headers=["Content-Type", GENERATION_HEADER],
        allow_credentials=False,
    )

    def error(status, code, message, headers=None):
        return JSONResponse(status_code=status, headers=headers,
                            content={"error": {"code": code, "message": message}})

    @app.exception_handler(ServiceError)
    async def service_error(request, exc):
        return error(exc.status, exc.code, exc.message)

    @app.exception_handler(ExperimentStorageError)
    async def experiment_storage_error(request, exc):
        logging.getLogger(__name__).error("Experiment storage operation failed", exc_info=exc)
        return error(503, "experiment_storage_unavailable", "Experiment storage is unavailable")

    @app.exception_handler(HistoryError)
    async def history_error(request, exc):
        logging.getLogger(__name__).error("History operation failed", exc_info=exc)
        return error(503, "history_unavailable", "History storage is unavailable")

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return error(422, "invalid_request", "Request failed schema validation")

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(exc.status_code, "http_error", "HTTP request could not be handled", exc.headers)

    @app.exception_handler(Exception)
    async def internal_error(request, exc):
        logging.getLogger(__name__).exception("Simulation request failed")
        return error(500, "internal_error", "Simulation operation failed")

    app.include_router(experiment_router)
    app.include_router(router, responses={code: {"model": ErrorResponse} for code in (400, 404, 409, 412, 422, 428, 500, 503)})
    app.include_router(intelligence_router, responses={
        code: {"model": ErrorResponse} for code in (400, 403, 404, 409, 412, 422, 428, 500, 502, 503, 504)
    })
    app.include_router(realtime_router, responses={
        code: {"model": ErrorResponse} for code in (400, 409, 412, 422, 428, 500, 503)
    })
    return app
