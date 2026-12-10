"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.formparsers import MultiPartException

from .api import edit as edit_routes
from .api import jobs as job_routes
from .api.deps import AppState
from .config import Settings, get_settings
from .errors import AppError, error_payload
from .jobs import JobManager
from .middleware import BodySizeLimitMiddleware, RateLimiter, SecurityHeadersMiddleware
from .tools import ToolRegistry

log = logging.getLogger("fileconverter")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    tools = ToolRegistry(settings)
    manager = JobManager(settings, tools)
    limiter = RateLimiter(settings.rate_limit_requests, settings.rate_limit_window_seconds)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await asyncio.to_thread(tools.refresh)
        available = sorted(k for k, v in tools.get().items() if v.available)
        log.info("external tools available: %s", ", ".join(available) or "none")
        await manager.start()
        try:
            yield
        finally:
            await manager.stop()

    is_prod = settings.environment == "production"
    app = FastAPI(
        title="File Converter API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None if is_prod else "/api/docs",
        redoc_url=None,
        openapi_url=None if is_prod else "/api/openapi.json",
    )
    app.state.fc = AppState(settings=settings, tools=tools, manager=manager, limiter=limiter)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
        expose_headers=["Content-Disposition"],
        max_age=600,
    )
    app.add_middleware(SecurityHeadersMiddleware, hsts=is_prod)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            {"error": exc.to_dict()}, status_code=exc.status_code, headers={"Cache-Control": "no-store"}
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors()})[:5]
        detail = "invalid " + (", ".join(f for f in fields if f) or "input")
        return JSONResponse({"error": error_payload("invalid_request", detail=detail)}, status_code=400)

    @app.exception_handler(MultiPartException)
    async def _multipart(_: Request, exc: MultiPartException) -> JSONResponse:
        return JSONResponse({"error": error_payload("invalid_request", detail="malformed upload")}, status_code=400)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return JSONResponse({"error": {"code": "not_found", "message": "Not found."}}, status_code=404)
        if exc.status_code == 405:
            return JSONResponse(
                {"error": {"code": "invalid_request", "message": "Method not allowed."}}, status_code=405
            )
        if exc.status_code == 400:
            return JSONResponse(
                {"error": error_payload("invalid_request", detail="malformed request")}, status_code=400
            )
        return JSONResponse({"error": {"code": "error", "message": "Request failed."}}, status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        ref = secrets.token_hex(4)
        log.exception("unhandled error ref=%s", ref)
        return JSONResponse({"error": error_payload("internal_error", reference=ref)}, status_code=500)

    app.include_router(job_routes.router)
    app.include_router(edit_routes.router)
    return app


app = create_app()
