from collections.abc import Callable
from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException
from backend.config import Settings
from backend.api.routes import router
from backend.api.intelligence import router as intelligence_router
from backend.intelligence.client import HTTPIntelligenceClient, IntelligenceClient
from backend.intelligence.service import IntegrationService
from backend.schemas import ErrorResponse
from backend.services.simulation import SimulationService, ServiceError


def create_app(
    settings: Settings | None = None, *,
    intelligence_client_factory: Callable[[], IntelligenceClient] | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        app.state.simulation = SimulationService(settings)
        try:
            client = None
            if intelligence_client_factory is not None:
                client = intelligence_client_factory()
            elif settings.intelligence.base_url is not None:
                client = HTTPIntelligenceClient(settings.intelligence)
            integration = IntegrationService(app.state.simulation, settings.intelligence, client)
            app.state.intelligence = integration
            try:
                yield
            finally:
                app.state.intelligence = None
                integration.close()
        finally:
            app.state.simulation.close()
            app.state.simulation = None

    app = FastAPI(title="SENTINEL development API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PATCH"], allow_headers=["Content-Type"],
        allow_credentials=False,
    )

    def error(status, code, message, headers=None):
        return JSONResponse(status_code=status, headers=headers,
                            content={"error": {"code": code, "message": message}})

    @app.exception_handler(ServiceError)
    async def service_error(request, exc):
        return error(exc.status, exc.code, exc.message)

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

    app.include_router(router, responses={code: {"model": ErrorResponse} for code in (400, 404, 409, 422, 500, 503)})
    app.include_router(intelligence_router, responses={
        code: {"model": ErrorResponse} for code in (403, 404, 409, 422, 500, 502, 503, 504)
    })
    return app
