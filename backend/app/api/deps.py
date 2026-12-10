"""Shared request helpers for the API routers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from starlette.requests import Request

from ..config import Settings
from ..errors import AppError
from ..jobs import JobManager
from ..middleware import RateLimiter
from ..registry import Operation, unavailable_reason
from ..tools import ToolRegistry


@dataclass
class AppState:
    settings: Settings
    tools: ToolRegistry
    manager: JobManager
    limiter: RateLimiter


def state(request: Request) -> AppState:
    st: AppState = request.app.state.fc
    return st


def client_ip(request: Request, trust_proxy: bool) -> str:
    if trust_proxy:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()[:64]
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request) -> None:
    st = state(request)
    if not st.limiter.allow(client_ip(request, st.settings.trust_proxy_headers)):
        raise AppError("rate_limited")


def ensure_available(op: Operation, st: AppState) -> None:
    if unavailable_reason(op, st.tools.get()) is not None:
        raise AppError("dependency_unavailable")


def form_str(value: Any, default: str = "") -> str:
    return value if isinstance(value, str) else default
