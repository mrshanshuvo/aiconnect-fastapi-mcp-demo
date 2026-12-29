"""FastAPI application serving REST catalog endpoints and stateless MCP HTTP at /mcp."""

from __future__ import annotations

import json
import os
from typing import Any

from fastapi import FastAPI, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from app.catalog import CATEGORIES, STACKS, search_stacks
from app.mcp_server import MAX_BODY_BYTES, SlidingWindowRateLimiter, handle_mcp_message

app = FastAPI(
    title="DevStack Advisor — FastAPI MCP Server",
    version="0.1.0",
    description="Stateless MCP Streamable HTTP server for TensorPass AI Connect.",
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
    allow_headers=["Content-Type", "Accept", "MCP-Protocol-Version"],
)

rate_limiter = SlidingWindowRateLimiter()


def _client_ip(request: Request) -> str:
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "devstack-advisor-mcp", "stack_count": len(STACKS)}


@app.get("/api/stacks")
def list_stacks(
    category: str | None = Query(default=None),
    language: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
) -> dict[str, Any]:
    items = search_stacks(category=category, language=language, keyword=keyword)
    return {"categories": list(CATEGORIES), "count": len(items), "stacks": items}


@app.post("/mcp")
async def mcp_post(request: Request) -> Response:
    allowed, retry_after = rate_limiter.allow(_client_ip(request))
    if not allowed:
        return JSONResponse(
            {"error": "Too many requests"},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Request body too large."}},
            status_code=413,
        )

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error."}},
            status_code=400,
        )

    if isinstance(payload, list):
        responses = [r for item in payload if (r := handle_mcp_message(item)) is not None]
        if not responses:
            return Response(status_code=202)
        result_obj: Any = responses
    else:
        resp = handle_mcp_message(payload)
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
