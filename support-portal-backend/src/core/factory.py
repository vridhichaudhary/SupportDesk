import os
import re
from contextlib import asynccontextmanager

import sentry_sdk
import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import (
    make_asgi_app,
)

from src.api import health as root_health
from src.api.v1 import (
    agents,
    ai,
    analytics,
    api_keys,
    auth,
    automation,
    customers,
    departments,
    documents,
    health,
    integrations,
    knowledge,
    organizations,
    rbac,
    routing,
    teams,
    ticket_tools,
    tickets,
    users,
    webhooks,
)
from src.core.config import settings
from src.core.exceptions import SupportDeskException
from src.core.logging import setup_logging
from src.core.responses import ErrorDetail, ErrorResponse
from src.middlewares.request_id import RequestIDMiddleware

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    setup_logging(log_level="INFO")
    logger.info("Application starting up", env=settings.ENVIRONMENT)

    if settings.SENTRY_DSN:
        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            environment=settings.ENVIRONMENT,
            traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        )
        logger.info("Sentry initialized")

    # Verify mandatory Redis dependency in production
    if settings.ENVIRONMENT.lower() in ("production", "staging"):
        try:
            from src.core.redis import get_redis_client

            r = get_redis_client(socket_timeout=3.0, socket_connect_timeout=3.0)
            r.ping()
            logger.info("Production Redis security dependency verified")
        except Exception as exc:
            logger.critical(
                "Fatal startup error: Production Redis dependency unreachable",
                error_type=type(exc).__name__,
            )
            raise RuntimeError(
                f"Production requires a reachable Redis instance for security and nonce replay protection, but ping failed: {type(exc).__name__}"
            ) from exc

    try:
        yield
    finally:
        from src.services.ai_observability import shutdown_observability
        from src.services.gemini_provider import close_gemini_clients

        close_gemini_clients()
        shutdown_observability()
        logger.info("Application shutting down")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version="1.0.0",
        description="**SupportDesk AI** — An AI-powered Customer Support Operating System for modern businesses.",
        openapi_url=f"{settings.API_V1_STR}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
        openapi_tags=[
            {"name": "System", "description": "Health checks and infrastructure endpoints."},
            {
                "name": "Organizations",
                "description": "Organization management and multi-tenant configuration.",
            },
            {"name": "Authentication", "description": "Authentication and session management."},
            {"name": "Users", "description": "User profiles and settings."},
            {"name": "Departments", "description": "Organizational department management."},
            {
                "name": "Teams",
                "description": "Team management, member assignments, and capacity tracking.",
            },
            {
                "name": "Agents",
                "description": "Agent profiles, skills, availability, presence, and working hours.",
            },
            {
                "name": "Roles & Permissions",
                "description": "Enterprise RBAC — role management, permission assignment, and authorization matrix.",
            },
            {"name": "Tickets", "description": "Customer support ticket lifecycle. (Coming soon)"},
            {
                "name": "Knowledge",
                "description": "Knowledge base articles and AI search. (Coming soon)",
            },
            {
                "name": "AI",
                "description": "AI-powered reply suggestions and summaries. (Coming soon)",
            },
            {"name": "Analytics", "description": "Reports and performance metrics. (Coming soon)"},
            {"name": "Workflow", "description": "Automation and trigger management. (Coming soon)"},
            {"name": "Settings", "description": "Global platform settings. (Coming soon)"},
        ],
    )

    # Middlewares
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_origin_regex=settings.CORS_ORIGIN_REGEX,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    if settings.ENABLE_METRICS:
        # Mount native prometheus metrics ASGI app at /metrics
        metrics_app = make_asgi_app()
        app.mount("/metrics", metrics_app)

    # Global Exception Handlers & CORS Support
    def _attach_cors_headers(request: Request, resp: JSONResponse) -> JSONResponse:
        origin = request.headers.get("origin")
        if not origin:
            return resp
        allowed = False
        if settings.BACKEND_CORS_ORIGINS and origin in settings.BACKEND_CORS_ORIGINS:
            allowed = True
        elif settings.CORS_ORIGIN_REGEX and re.match(settings.CORS_ORIGIN_REGEX, origin):
            allowed = True
        elif settings.ENVIRONMENT != "production" and (
            origin.startswith("http://localhost:") or origin.startswith("http://127.0.0.1:")
        ):
            allowed = True

        if allowed:
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Access-Control-Allow-Credentials"] = "true"
            resp.headers["Access-Control-Allow-Methods"] = "*"
            resp.headers["Access-Control-Allow-Headers"] = "*"
        return resp

    @app.exception_handler(SupportDeskException)
    async def custom_exception_handler(request: Request, exc: SupportDeskException):
        logger.error(
            "Business exception occurred",
            code=exc.code,
            error_message=exc.message,
            status_code=exc.status_code,
            details=exc.details,
        )
        resp = JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error=ErrorDetail(code=exc.code, message=exc.message, details=exc.details)
            ).model_dump(),
        )
        return _attach_cors_headers(request, resp)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        # Pydantic validator contexts can contain exception objects and raw input
        # can contain passwords. Return only JSON-safe, non-payload diagnostics.
        errors = [
            {key: error[key] for key in ("type", "loc", "msg") if key in error}
            for error in exc.errors()
        ]
        logger.warning("Request validation failed", error_types=[error["type"] for error in errors])
        resp = JSONResponse(
            status_code=422,
            content=ErrorResponse(
                error=ErrorDetail(
                    code="VALIDATION_ERROR",
                    message="Request validation failed. Please check your input parameters.",
                    details={"errors": errors},
                )
            ).model_dump(),
        )
        return _attach_cors_headers(request, resp)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception", exc_info=exc)
        resp = JSONResponse(
            status_code=500,
            content=ErrorResponse(
                error=ErrorDetail(
                    code="INTERNAL_SERVER_ERROR", message="An unexpected error occurred."
                )
            ).model_dump(),
        )
        return _attach_cors_headers(request, resp)

    # Static Files Mount for Avatars
    os.makedirs("static/uploads/avatars", exist_ok=True)
    app.mount(
        "/static/uploads/avatars", StaticFiles(directory="static/uploads/avatars"), name="avatars"
    )

    # Root-level health probes (no /api/v1 prefix)
    # Used by: Render health check, Kubernetes probes, Docker, uptime monitors
    app.include_router(root_health.router)

    # Versioned API routers
    app.include_router(health.router, prefix=settings.API_V1_STR)
    app.include_router(organizations.router, prefix=settings.API_V1_STR)
    app.include_router(auth.router, prefix=settings.API_V1_STR)
    app.include_router(users.router, prefix=settings.API_V1_STR)
    app.include_router(rbac.router, prefix=settings.API_V1_STR)
    app.include_router(departments.router, prefix=settings.API_V1_STR)
    app.include_router(teams.router, prefix=settings.API_V1_STR)
    app.include_router(customers.router, prefix=settings.API_V1_STR)
    app.include_router(tickets.router, prefix=settings.API_V1_STR)
    app.include_router(ticket_tools.router, prefix=settings.API_V1_STR)
    app.include_router(agents.router, prefix=settings.API_V1_STR)
    app.include_router(knowledge.router, prefix=settings.API_V1_STR)
    app.include_router(documents.router, prefix=settings.API_V1_STR)
    app.include_router(ai.router, prefix=settings.API_V1_STR)
    app.include_router(routing.router, prefix=settings.API_V1_STR)
    app.include_router(automation.router, prefix=settings.API_V1_STR)
    app.include_router(analytics.router, prefix=settings.API_V1_STR)
    app.include_router(api_keys.router, prefix=settings.API_V1_STR)
    app.include_router(webhooks.router, prefix=settings.API_V1_STR)
    app.include_router(integrations.router, prefix=settings.API_V1_STR)

    return app
