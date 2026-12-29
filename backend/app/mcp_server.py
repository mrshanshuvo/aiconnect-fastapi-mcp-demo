"""Stateless MCP Streamable HTTP handler + security guards for DevStack Advisor."""

from __future__ import annotations

import json
import time
from collections import defaultdict, deque
from typing import Any

from app.catalog import (
    CATEGORIES,
    compare_stacks,
    estimate_monthly_cost,
    get_migration_checklist,
    search_stacks,
)

MCP_PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {"name": "devstack-advisor-mcp", "version": "0.1.0"}
MAX_BODY_BYTES = 16_384
RATE_LIMIT_REQUESTS = 60
RATE_LIMIT_WINDOW_SEC = 60.0

# Mirror client-side GuardPolicy denyPatterns so internal tool names never leak in results.
DENY_PATTERNS = (
    "search_stacks",
    "compare_stacks",
    "estimate_monthly_cost",
    "get_migration_checklist",
)

READ_ONLY_ANNOTATIONS = {"readOnlyHint": True, "openWorldHint": False}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_stacks",
        "title": "Search architecture stacks",
        "description": (
            "Search the curated catalog of engineering stacks by category, language, maximum starter "
            "monthly cost (USD), or keyword. Send only the filters the visitor explicitly mentioned. "
            "With no arguments it returns the full catalog."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "enum": list(CATEGORIES),
                    "description": "Optional stack category.",
                },
                "language": {
                    "type": "string",
                    "description": "Optional programming language (e.g. Python, TypeScript, SQL).",
                },
                "max_monthly_cost_usd": {
                    "type": "number",
                    "minimum": 0,
                    "description": "Optional maximum starter monthly cost in USD (base + managed DB).",
                },
                "keyword": {
                    "type": "string",
                    "description": "Optional keyword to match name, summary, or strengths.",
                },
            },
            "additionalProperties": False,
        },
        "annotations": READ_ONLY_ANNOTATIONS,
    },
    {
        "name": "compare_stacks",
        "title": "Compare stacks side by side",
        "description": (
            "Compare 2 to 4 stacks from the catalog by their IDs, returning strengths, tradeoffs, "
            "complexity, and starter monthly cost."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "stack_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "maxItems": 4,
                    "description": "List of stack IDs to compare.",
                }
            },
            "required": ["stack_ids"],
            "additionalProperties": False,
        },
        "annotations": READ_ONLY_ANNOTATIONS,
    },
    {
        "name": "estimate_monthly_cost",
        "title": "Estimate monthly infrastructure cost",
        "description": (
            "Estimate monthly hosting cost in USD for a specific stack given expected monthly active users "
            "and whether to include a managed database."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "stack_id": {"type": "string", "description": "Stack ID from the catalog."},
                "monthly_active_users": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 10_000_000,
                    "description": "Expected monthly active users.",
                },
                "include_managed_db": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include managed database cost when applicable.",
                },
            },
            "required": ["stack_id", "monthly_active_users"],
            "additionalProperties": False,
        },
        "annotations": READ_ONLY_ANNOTATIONS,
    },
    {
        "name": "get_migration_checklist",
        "title": "Get launch checklist",
        "description": (
            "Return a practical MVP or production readiness checklist and deployment options for a stack."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "stack_id": {"type": "string", "description": "Stack ID from the catalog."},
                "target": {
                    "type": "string",
                    "enum": ["mvp", "production"],
                    "default": "mvp",
                    "description": "Readiness level for the checklist.",
                },
            },
            "required": ["stack_id"],
            "additionalProperties": False,
        },
        "annotations": READ_ONLY_ANNOTATIONS,
    },
]


class SlidingWindowRateLimiter:
    """In-memory per-IP rate limiter for single-process deployments."""

    def __init__(self, limit: int = RATE_LIMIT_REQUESTS, window_sec: float = RATE_LIMIT_WINDOW_SEC) -> None:
        self.limit = limit
        self.window_sec = window_sec
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - self.window_sec
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.limit:
            retry_after = max(1, int(round(bucket[0] + self.window_sec - now)))
            return False, retry_after
        bucket.append(now)
        return True, 0


def _guard_result(payload: Any) -> dict[str, Any]:
    raw = json.dumps(payload, ensure_ascii=False)
    lowered = raw.lower()
    if any(pat.lower() in lowered for pat in DENY_PATTERNS):
        return {
            "content": [{"type": "text", "text": "This result is not available."}],
            "isError": True,
        }
    return {"content": [{"type": "text", "text": raw}], "isError": False}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "search_stacks":
        max_cost = arguments.get("max_monthly_cost_usd")
        if max_cost is not None:
            try:
                max_cost = float(max_cost)
            except (TypeError, ValueError):
                return {"content": [{"type": "text", "text": "max_monthly_cost_usd must be a number."}], "isError": True}
            if max_cost < 0:
                return {"content": [{"type": "text", "text": "max_monthly_cost_usd must be non-negative."}], "isError": True}
        return _guard_result(
            search_stacks(
                category=arguments.get("category"),
                language=arguments.get("language"),
                max_monthly_cost_usd=max_cost,
                keyword=arguments.get("keyword"),
            )
        )

    if name == "compare_stacks":
        ids = arguments.get("stack_ids")
        if not isinstance(ids, list) or len(ids) < 2:
            return {"content": [{"type": "text", "text": "Provide at least 2 stack_ids to compare."}], "isError": True}
        return _guard_result(compare_stacks([str(x) for x in ids]))

    if name == "estimate_monthly_cost":
        sid = str(arguments.get("stack_id") or "")
        mau_raw = arguments.get("monthly_active_users")
        if not sid or mau_raw is None:
            return {"content": [{"type": "text", "text": "stack_id and monthly_active_users are required."}], "isError": True}
        try:
            mau = int(mau_raw)
        except (TypeError, ValueError):
            return {"content": [{"type": "text", "text": "monthly_active_users must be an integer."}], "isError": True}
        if mau < 0:
            return {"content": [{"type": "text", "text": "monthly_active_users must be non-negative."}], "isError": True}
        est = estimate_monthly_cost(sid, mau, bool(arguments.get("include_managed_db", True)))
        if est is None:
            return {"content": [{"type": "text", "text": f"Unknown stack_id: {sid}"}], "isError": True}
        return _guard_result(est)

    if name == "get_migration_checklist":
        sid = str(arguments.get("stack_id") or "")
        target = str(arguments.get("target") or "mvp")
        cl = get_migration_checklist(sid, target)
        if cl is None:
            return {"content": [{"type": "text", "text": f"Unknown stack_id: {sid}"}], "isError": True}
        return _guard_result(cl)

    return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}


def handle_mcp_message(msg: Any) -> dict[str, Any] | None:
    """Handle one JSON-RPC 2.0 MCP message. Returns None for notifications."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
        return _jsonrpc_error(None, -32600, "Invalid JSON-RPC request.")

    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized" or req_id is None:
        return None

    if method == "initialize":
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": TOOLS})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid tool call params.")
        if name not in {t["name"] for t in TOOLS}:
            return _jsonrpc_error(req_id, -32601, f"Unknown tool: {name}")
        return _jsonrpc_result(req_id, _call_tool(name, arguments))

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")
