"""Unit and integration tests for DevStack Advisor FastAPI + MCP server."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.main import app, rate_limiter

client = TestClient(app)


def setup_function() -> None:
    rate_limiter._hits.clear()


def test_health_and_catalog() -> None:
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    c = client.get("/api/stacks")
    assert c.status_code == 200
    assert c.json()["count"] >= 8

    filtered = client.get("/api/stacks?category=AI%20/%20LLM")
    assert filtered.status_code == 200
    assert all(s["category"] == "AI / LLM" for s in filtered.json()["stacks"])


def test_mcp_initialize_and_tools_list() -> None:
    init = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "devstack-advisor-mcp"

    notif = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert notif.status_code == 202

    tl = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert tl.status_code == 200
    names = {t["name"] for t in tl.json()["result"]["tools"]}
    assert names == {"search_stacks", "compare_stacks", "estimate_monthly_cost", "get_migration_checklist"}


def test_mcp_tool_calls() -> None:
    r1 = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "search_stacks", "arguments": {"language": "Python", "max_monthly_cost_usd": 45}},
        },
    )
    assert r1.status_code == 200
    data1 = json.loads(r1.json()["result"]["content"][0]["text"])
    assert len(data1) >= 1
    assert all("Python" in s["languages"] for s in data1)

    r2 = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {"name": "compare_stacks", "arguments": {"stack_ids": ["nextjs-fastapi-postgres", "aiconnect-mcp-byoa"]}},
        },
    )
    assert r2.status_code == 200
    data2 = json.loads(r2.json()["result"]["content"][0]["text"])
    assert len(data2["compared"]) == 2
    assert data2["missing_ids"] == []

    r3 = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {"name": "estimate_monthly_cost", "arguments": {"stack_id": "aiconnect-mcp-byoa", "monthly_active_users": 20000}},
        },
    )
    assert r3.status_code == 200
    data3 = json.loads(r3.json()["result"]["content"][0]["text"])
    assert data3["estimated_total_monthly_usd"] == 17.0

    r4 = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 13,
            "method": "tools/call",
            "params": {"name": "get_migration_checklist", "arguments": {"stack_id": "nextjs-fastapi-postgres", "target": "production"}},
        },
    )
    assert r4.status_code == 200
    data4 = json.loads(r4.json()["result"]["content"][0]["text"])
    assert data4["target"] == "production"
    assert len(data4["checklist"]) >= 4


def test_mcp_error_handling_and_limits() -> None:
    assert client.get("/mcp").status_code == 405
    assert client.delete("/mcp").status_code == 405

    bad_json = client.post("/mcp", content=b"{bad", headers={"Content-Type": "application/json"})
    assert bad_json.status_code == 400
    assert bad_json.json()["error"]["code"] == -32700

    unknown_tool = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {"name": "does_not_exist"}},
    )
    assert unknown_tool.status_code == 200
    assert unknown_tool.json()["error"]["code"] == -32601

    oversized = client.post("/mcp", content=b"x" * 20_000, headers={"Content-Type": "application/json"})
    assert oversized.status_code == 413

    sse = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 5, "method": "ping"},
        headers={"Accept": "text/event-stream"},
    )
    assert sse.status_code == 200
    assert "text/event-stream" in sse.headers["content-type"]
    assert "event: message" in sse.text


def test_rate_limit_enforced() -> None:
    for _ in range(60):
        resp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        assert resp.status_code == 200
    blocked = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert blocked.status_code == 429
    assert "retry-after" in {k.lower() for k in blocked.headers.keys()}
