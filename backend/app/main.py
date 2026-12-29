"""FastAPI application serving REST catalog endpoints and stateless MCP HTTP at /mcp."""

from __future__ import annotations

import json
import os
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from app.catalog import CATEGORIES, STACKS, search_stacks
from app.mcp_server import MAX_BODY_BYTES, SlidingWindowRateLimiter, handle_mcp_message
from app.observability import (
    CORRELATION_ID_HEADER,
    REQUEST_ID_HEADER,
    capture_exception,
    configure_logging,
    get_environment,
    get_release,
    get_request_id,
    get_service_name,
    init_error_monitoring,
    is_sentry_configured,
    request_id_var,
    sanitize_request_id,
)

logger = configure_logging()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_error_monitoring(logger)
    logger.info(
        "service_started",
        extra={
            "event": "service_started",
            "status_code": 200,
        },
    )
    yield
    logger.info("service_stopping", extra={"event": "service_stopping"})


app = FastAPI(
    title="DevStack Advisor — FastAPI MCP Server",
    version="0.1.0",
    description="Stateless MCP Streamable HTTP server for TensorPass AI Connect.",
    lifespan=lifespan,
)

allowed_origins = [
    o.strip()
    for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "MCP-Protocol-Version", REQUEST_ID_HEADER, CORRELATION_ID_HEADER],
    expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
)

rate_limiter = SlidingWindowRateLimiter()


def _route_label(request: Request) -> str:
    """Return the route template or path without query strings."""
    route = request.scope.get("route")
    if route is not None and getattr(route, "path", None):
        return str(route.path)
    return request.url.path


@app.middleware("http")
async def request_context_middleware(request: Request, call_next: Any) -> Response:
    raw_id = request.headers.get(REQUEST_ID_HEADER) or request.headers.get(CORRELATION_ID_HEADER)
    req_id = sanitize_request_id(raw_id)
    token = request_id_var.set(req_id)
    start = time.perf_counter()
    try:
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            logger.error(
                "unhandled_exception",
                exc_info=True,
                extra={
                    "event": "unhandled_exception",
                    "method": request.method,
                    "route": _route_label(request),
                    "status_code": 500,
                    "duration_ms": duration_ms,
                    "error_type": type(exc).__name__,
                },
            )
            capture_exception(exc, request_id=req_id)
            return JSONResponse(
                {"error": "Internal server error", "request_id": req_id},
                status_code=500,
                headers={REQUEST_ID_HEADER: req_id},
            )

        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers[REQUEST_ID_HEADER] = req_id

        status = response.status_code
        level_fn = logger.info
        if status >= 500:
            level_fn = logger.error
        elif status >= 400:
            level_fn = logger.warning

        level_fn(
            "http_request",
            extra={
                "event": "http_request",
                "method": request.method,
                "route": _route_label(request),
                "status_code": status,
                "duration_ms": duration_ms,
            },
        )
        return response
    finally:
        request_id_var.reset(token)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    req_id = get_request_id()
    logger.error(
        "unhandled_exception",
        exc_info=exc,
        extra={
            "event": "unhandled_exception",
            "method": request.method,
            "route": _route_label(request),
            "status_code": 500,
            "error_type": type(exc).__name__,
        },
    )
    capture_exception(exc, request_id=req_id)
    return JSONResponse(
        {"error": "Internal server error", "request_id": req_id},
        status_code=500,
        headers={REQUEST_ID_HEADER: req_id},
    )


def _client_ip(request: Request) -> str:
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": get_service_name(), "stack_count": len(STACKS)}


@app.get("/health/live")
def health_live() -> dict[str, Any]:
    """Liveness probe: confirms the process can handle HTTP requests."""
    return {"status": "ok", "service": get_service_name()}


@app.get("/health/ready")
def health_ready() -> JSONResponse:
    """Readiness probe: checks actual in-process catalog state without faking external checks."""
    catalog_ok = len(STACKS) > 0
    payload: dict[str, Any] = {
        "status": "ready" if catalog_ok else "not_ready",
        "service": get_service_name(),
        "environment": get_environment(),
        "checks": {
            "catalog": {"status": "ok" if catalog_ok else "error", "stack_count": len(STACKS)},
            "error_monitoring": {"configured": is_sentry_configured()},
        },
    }
    release = get_release()
    if release:
        payload["release"] = release
    return JSONResponse(
        payload,
        status_code=200 if catalog_ok else 503,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/stacks")
def list_stacks(
    category: str | None = Query(default=None),
    language: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
) -> dict[str, Any]:
    items = search_stacks(category=category, language=language, keyword=keyword)
    return {"categories": list(CATEGORIES), "count": len(items), "stacks": items}


def _extract_mcp_log_meta(msg: Any) -> dict[str, str]:
    """Extract only safe RPC method and tool name — never arguments or user prompts."""
    meta: dict[str, str] = {}
    if isinstance(msg, dict):
        method = msg.get("method")
        if isinstance(method, str) and method:
            meta["mcp_method"] = method[:64]
        if method == "tools/call":
            params = msg.get("params")
            if isinstance(params, dict):
                tool_name = params.get("name")
                if isinstance(tool_name, str) and tool_name:
                    meta["mcp_tool"] = tool_name[:64]
    return meta


@app.post("/mcp")
async def mcp_post(request: Request) -> Response:
    allowed, retry_after = rate_limiter.allow(_client_ip(request))
    if not allowed:
        logger.warning(
            "rate_limit_exceeded",
            extra={
                "event": "rate_limit_exceeded",
                "method": "POST",
                "route": "/mcp",
                "status_code": 429,
            },
        )
        return JSONResponse(
            {"error": "Too many requests"},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        logger.warning(
            "mcp_body_too_large",
            extra={
                "event": "mcp_body_too_large",
                "method": "POST",
                "route": "/mcp",
                "status_code": 413,
            },
        )
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Request body too large."}},
            status_code=413,
        )

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        logger.warning(
            "mcp_parse_error",
            extra={
                "event": "mcp_parse_error",
                "method": "POST",
                "route": "/mcp",
                "status_code": 400,
                "error_code": -32700,
            },
        )
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error."}},
            status_code=400,
        )

    if isinstance(payload, list):
        responses = [r for item in payload if (r := handle_mcp_message(item)) is not None]
        logger.info(
            "mcp_batch_handled",
            extra={
                "event": "mcp_batch_handled",
                "method": "POST",
                "route": "/mcp",
                "mcp_method": "batch",
            },
        )
        if not responses:
            return Response(status_code=202)
        result_obj: Any = responses
    else:
        meta = _extract_mcp_log_meta(payload)
        resp = handle_mcp_message(payload)
        logger.info(
            "mcp_message_handled",
            extra={
                "event": "mcp_message_handled",
                "method": "POST",
                "route": "/mcp",
                **meta,
            },
        )
        if resp is None:
            return Response(status_code=202)
        result_obj = resp

    accept = request.headers.get("accept", "")
    # Support Streamable HTTP SSE when the MCP client asks for text/event-stream.
    if "text/event-stream" in accept and "application/json" not in accept:
        body = f"event: message\ndata: {json.dumps(result_obj, ensure_ascii=False)}\n\n"
        return StreamingResponse(iter([body]), media_type="text/event-stream")

    return JSONResponse(result_obj, status_code=200)


@app.api_route("/mcp", methods=["GET", "DELETE"])
def mcp_method_not_allowed() -> JSONResponse:
    return JSONResponse({"error": "Method not allowed"}, status_code=405, headers={"Allow": "POST"})
