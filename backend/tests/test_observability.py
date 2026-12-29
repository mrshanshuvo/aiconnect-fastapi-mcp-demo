"""Tests for structured logging, request IDs, redaction, health checks, and Sentry integration."""

from __future__ import annotations

import json
import logging
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app import observability
from app.main import app, rate_limiter

client = TestClient(app, raise_server_exceptions=False)


def setup_function() -> None:
    rate_limiter._hits.clear()


def _capture_app_logs(caplog):
    app_logger = logging.getLogger("devstack_advisor")
    app_logger.addHandler(caplog.handler)
    return app_logger


def _release_app_logs(app_logger, caplog) -> None:
    app_logger.removeHandler(caplog.handler)


def _parse_json_records(caplog_records: list[logging.LogRecord]) -> list[dict]:
    formatter = observability.JsonLogFormatter()
    return [json.loads(formatter.format(r)) for r in caplog_records]


def test_request_id_generated_and_propagated(caplog) -> None:
    app_logger = _capture_app_logs(caplog)
    try:
        with caplog.at_level(logging.INFO, logger="devstack_advisor"):
            resp = client.get("/health")
    finally:
        _release_app_logs(app_logger, caplog)
    assert resp.status_code == 200
    req_id = resp.headers.get("X-Request-ID")
    assert req_id
    assert len(req_id) >= 16

    parsed = _parse_json_records(caplog.records)
    http_logs = [e for e in parsed if e["event"] == "http_request"]
    assert len(http_logs) >= 1
    entry = http_logs[-1]
    for field in ("timestamp", "level", "service", "environment", "event", "method", "route", "status_code", "duration_ms", "request_id"):
        assert field in entry
    assert entry["request_id"] == req_id
    assert entry["method"] == "GET"
    assert entry["route"] == "/health"
    assert entry["status_code"] == 200
    assert isinstance(entry["duration_ms"], (int, float))
    assert entry["timestamp"].endswith("Z")


def test_valid_external_request_id_reused() -> None:
    resp = client.get("/health", headers={"X-Request-ID": "trace-abc_123.01"})
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID") == "trace-abc_123.01"


def test_invalid_external_request_id_sanitized() -> None:
    resp = client.get("/health", headers={"X-Request-ID": "bad id with spaces;drop\t"})
    assert resp.status_code == 200
    returned = resp.headers.get("X-Request-ID", "")
    assert returned != "bad id with spaces;drop\t"
    assert len(returned) >= 16


def test_query_string_and_mcp_arguments_not_logged(caplog) -> None:
    app_logger = _capture_app_logs(caplog)
    try:
        with caplog.at_level(logging.INFO, logger="devstack_advisor"):
            client.get("/api/stacks?keyword=super-secret-query&token=abc123456")
            client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "search_stacks", "arguments": {"keyword": "private-prompt-text"}},
                },
            )
    finally:
        _release_app_logs(app_logger, caplog)
    raw = "\n".join(json.dumps(e) for e in _parse_json_records(caplog.records))
    assert "super-secret-query" not in raw
    assert "abc123456" not in raw
    assert "private-prompt-text" not in raw
    assert "search_stacks" in raw


def test_sensitive_data_redaction() -> None:
    data = {
        "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.secret",
        "cookie": "session=xyz",
        "api_key": "tpk_1234567890abcdef",
        "note": "DSN https://abcd1234@o123.ingest.sentry.io/456789 and Bearer mytoken123",
    }
    cleaned = observability.redact_mapping(data)
    assert cleaned["authorization"] == "[REDACTED]"
    assert cleaned["cookie"] == "[REDACTED]"
    assert cleaned["api_key"] == "[REDACTED]"
    assert "sentry.io" not in cleaned["note"]
    assert "mytoken123" not in cleaned["note"]
    assert "[REDACTED_SENTRY_DSN]" in cleaned["note"]
    assert "Bearer [REDACTED]" in cleaned["note"]


def test_client_errors_logged_as_warning_not_error(caplog) -> None:
    app_logger = _capture_app_logs(caplog)
    try:
        with caplog.at_level(logging.INFO, logger="devstack_advisor"):
            resp = client.get("/mcp")
    finally:
        _release_app_logs(app_logger, caplog)
    assert resp.status_code == 405
    http_records = [r for r in caplog.records if getattr(r, "event", None) == "http_request"]
    assert len(http_records) >= 1
    assert http_records[-1].levelname == "WARNING"


def test_unhandled_exception_returns_safe_500_and_logs_trace(caplog) -> None:
    app_logger = _capture_app_logs(caplog)
    try:
        with patch("app.main.search_stacks", side_effect=RuntimeError("boom Bearer secret_tok_999")):
            with patch("app.main.capture_exception") as mock_capture:
                with caplog.at_level(logging.INFO, logger="devstack_advisor"):
                    resp = client.get("/api/stacks", headers={"X-Request-ID": "err-test-001"})
    finally:
        _release_app_logs(app_logger, caplog)
    assert resp.status_code == 500
    assert resp.headers.get("X-Request-ID") == "err-test-001"
    body = resp.json()
    assert body == {"error": "Internal server error", "request_id": "err-test-001"}
    assert "Traceback" not in resp.text
    assert "secret_tok_999" not in resp.text

    parsed = _parse_json_records(caplog.records)
    err_logs = [e for e in parsed if e["event"] == "unhandled_exception"]
    assert len(err_logs) == 1
    assert err_logs[0]["level"] == "ERROR"
    assert err_logs[0]["request_id"] == "err-test-001"
    assert "exception" in err_logs[0]
    assert "secret_tok_999" not in err_logs[0]["exception"]
    mock_capture.assert_called_once()


def test_health_live_and_ready_endpoints() -> None:
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ready"
    assert body["checks"]["catalog"]["status"] == "ok"
    assert body["checks"]["catalog"]["stack_count"] >= 8
    assert isinstance(body["checks"]["error_monitoring"]["configured"], bool)


def test_sentry_disabled_without_dsn(monkeypatch) -> None:
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert observability.init_error_monitoring() is False
    assert observability.is_sentry_configured() is False


def test_sentry_init_and_capture_with_mocked_sdk(monkeypatch) -> None:
    monkeypatch.setenv("SENTRY_DSN", "https://public@o123.ingest.sentry.io/456")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_RELEASE", "abcdef1234567890")
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "0.1")

    fake_scope = MagicMock()
    fake_sdk = MagicMock()
    fake_sdk.push_scope.return_value.__enter__.return_value = fake_scope

    with patch.object(observability, "sentry_sdk", fake_sdk):
        initialized = observability.init_error_monitoring()
        assert initialized is True
        fake_sdk.init.assert_called_once()
        kwargs = fake_sdk.init.call_args.kwargs
        assert kwargs["send_default_pii"] is False
        assert kwargs["include_local_variables"] is False
        assert kwargs["environment"] == "production"
        assert kwargs["release"] == "abcdef1234567890"
        assert kwargs["traces_sample_rate"] == 0.1
        assert kwargs["before_send"] is observability.scrub_sentry_event

        err = RuntimeError("mock failure")
        observability.capture_exception(err, request_id="req-xyz-789")
        fake_scope.set_tag.assert_any_call("request_id", "req-xyz-789")
        fake_sdk.capture_exception.assert_called_once_with(err)

    observability._sentry_initialized = False


def test_sentry_event_scrubbing() -> None:
    raw_event = {
        "user": {"email": "dev@example.com", "ip_address": "1.2.3.4"},
        "request": {
            "data": {"prompt": "secret user prompt"},
            "cookies": {"session": "abc"},
            "query_string": "api_key=123",
            "headers": {
                "Authorization": "Bearer secret-token",
                "Cookie": "session=abc",
                "Accept": "application/json",
            },
        },
        "extra": {"api_key": "tpk_abcdef123456789"},
        "exception": {"values": [{"value": "Failed with Bearer secret-abc123"}]},
    }
    scrubbed = observability.scrub_sentry_event(raw_event)
    assert "user" not in scrubbed
    assert "data" not in scrubbed["request"]
    assert "cookies" not in scrubbed["request"]
    assert "query_string" not in scrubbed["request"]
    assert scrubbed["request"]["headers"]["Authorization"] == "[REDACTED]"
    assert scrubbed["request"]["headers"]["Cookie"] == "[REDACTED]"
    assert scrubbed["request"]["headers"]["Accept"] == "application/json"
    assert scrubbed["extra"]["api_key"] == "[REDACTED]"
    assert "secret-abc123" not in scrubbed["exception"]["values"][0]["value"]
