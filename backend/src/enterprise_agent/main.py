from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import text

from enterprise_agent import __version__
from enterprise_agent.api import agents, approvals, auth, conversations, resources, runs
from enterprise_agent.config import get_settings
from enterprise_agent.database import SessionFactory

settings = get_settings()
structlog.configure(processors=[structlog.processors.JSONRenderer()])
logger = structlog.get_logger()
REQUESTS = Counter("agent_http_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram("agent_http_request_seconds", "HTTP latency", ["method", "path"])

app = FastAPI(
    title="Enterprise AI Agent Platform",
    version=__version__,
    description="Supervised, durable, multi-tenant AI agent workflows.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = request.headers.get("X-Request-ID", str(uuid4()))
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("request.failed", request_id=request_id, path=request.url.path)
        response = JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "An unexpected error occurred.",
                    "details": [],
                    "request_id": request_id,
                    "retryable": False,
                }
            },
        )
    elapsed = time.perf_counter() - start
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path)
    REQUESTS.labels(request.method, path, response.status_code).inc()
    LATENCY.labels(request.method, path).observe(elapsed)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/health/live", tags=["operations"])
async def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["operations"])
async def ready() -> dict[str, str]:
    async with SessionFactory() as session:
        await session.execute(text("SELECT 1"))
    return {"status": "ready"}


@app.get("/version", tags=["operations"])
async def version() -> dict[str, str]:
    return {"version": __version__}


@app.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


for router in (
    auth.router,
    agents.router,
    conversations.router,
    runs.router,
    approvals.router,
    resources.router,
):
    app.include_router(router, prefix="/api/v1")
