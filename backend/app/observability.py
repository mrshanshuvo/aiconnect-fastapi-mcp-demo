"""Structured logging, request correlation, sensitive-data redaction, and Sentry setup."""

from __future__ import annotations

import contextvars
import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

try:
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration
except ImportError:  # pragma: no cover - optional at runtime if dependency missing
    sentry_sdk = None  # type: ignore[assignment]
    FastApiIntegration = None  # type: ignore[assignment]
    StarletteIntegration = None  # type: ignore[assignment]

SERVICE_NAME = "devstack-advisor-mcp"
REQUEST_ID_HEADER = "X-Request-ID"
CORRELATION_ID_HEADER = "X-Correlation-ID"
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")

# Context variable holding the active request correlation ID for the current async task/thread.
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_SENSITIVE_KEY_PARTS = (
    "authorization",
    "cookie",
    "set-cookie",
    "password",
    "secret",
    "api_key",
    "apikey",
    "x-api-key",
    "token",
    "dsn",
    "prompt",
    "raw_body",
    "request_body",
)

_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer [REDACTED]"),
    (re.compile(r"https?://[^\s/@]+:[^\s/@]+@[^\s]+"), "[REDACTED_URL_WITH_CREDENTIALS]"),
    (re.compile(r"https?://[A-Za-z0-9]+@[^\s/]*sentry\.io/\S+"), "[REDACTED_SENTRY_DSN]"),
    (re.compile(r"\b(tpk_|sk-|ghp_|gho_|sntrys_)[A-Za-z0-9_-]{8,}"), "[REDACTED_TOKEN]"),
)

_EXTRA_FIELDS = (
    "event",
    "method",
    "route",
    "status_code",
    "duration_ms",
    "mcp_method",
    "mcp_tool",
    "error_type",
    "error_code",
    "reason",
)


def get_service_name() -> str:
    return os.environ.get("SERVICE_NAME", SERVICE_NAME).strip() or SERVICE_NAME


def get_environment() -> str:
    for var in ("APP_ENV", "ENVIRONMENT"):
        val = os.environ.get(var, "").strip()
        if val:
            return val.lower()
    if os.environ.get("RENDER"):
        return "production"
    return "development"


def get_release() -> str | None:
    for var in ("APP_RELEASE", "RENDER_GIT_COMMIT", "GIT_COMMIT"):
        val = os.environ.get(var, "").strip()
        if val:
            return val[:12] if len(val) > 12 and re.fullmatch(r"[0-9a-fA-F]{40}", val) else val
    return None


def get_request_id() -> str:
    return request_id_var.get()


def sanitize_request_id(raw: str | None) -> str:
    """Return a validated externally supplied request ID, or generate a new UUID4."""
    if raw:
        candidate = raw.strip()
        if _SAFE_REQUEST_ID_RE.fullmatch(candidate):
            return candidate
    return str(uuid4())


def redact_text(value: str) -> str:
    sanitized = value
    for pattern, replacement in _REDACT_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def redact_mapping(data: dict[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive keys and token/DSN patterns in a dictionary."""
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        if _is_sensitive_key(str(key)):
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[key] = redact_mapping(value)
        elif isinstance(value, list):
            cleaned[key] = [
                redact_mapping(item)
                if isinstance(item, dict)
                else (redact_text(item) if isinstance(item, str) else item)
                for item in value
            ]
        elif isinstance(value, str):
            cleaned[key] = redact_text(value)
        else:
            cleaned[key] = value
    return cleaned


class JsonLogFormatter(logging.Formatter):
    """Machine-readable single-line JSON formatter for production logs."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "service": get_service_name(),
            "environment": get_environment(),
            "logger": record.name,
            "event": getattr(record, "event", None) or record.getMessage(),
            "request_id": getattr(record, "request_id", None) or get_request_id(),
        }
        release = get_release()
        if release:
            payload["release"] = release

        message = record.getMessage()
        if getattr(record, "event", None) and message and message != payload["event"]:
            payload["message"] = redact_text(message)
        elif isinstance(payload["event"], str):
            payload["event"] = redact_text(payload["event"])

        for field in _EXTRA_FIELDS:
            if field == "event":
                continue
            val = getattr(record, field, None)
            if val is not None:
                payload[field] = redact_text(val) if isinstance(val, str) else val

        if record.exc_info:
            payload["exception"] = redact_text(self.formatException(record.exc_info))

        return json.dumps(redact_mapping(payload), ensure_ascii=False, separators=(",", ":"))


class ReadableDevFormatter(logging.Formatter):
    """Concise human-readable log formatter for local development."""

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        req_id = getattr(record, "request_id", None) or get_request_id()
        event = getattr(record, "event", None) or record.getMessage()
        parts = [f"{ts} {record.levelname:<7} [{req_id}] {redact_text(str(event))}"]
        for field in ("method", "route", "status_code", "duration_ms", "mcp_method", "mcp_tool", "error_type"):
            val = getattr(record, field, None)
            if val is not None:
                parts.append(f"{field}={redact_text(str(val))}")
        line = " ".join(parts)
        if record.exc_info:
            line = f"{line}\n{redact_text(self.formatException(record.exc_info))}"
        return line


def resolve_log_format() -> str:
    configured = os.environ.get("LOG_FORMAT", "").strip().lower()
    if configured in ("json", "text"):
        return configured
    return "json" if get_environment() == "production" else "text"


class RequestIdFilter(logging.Filter):
    """Stamp the active request_id onto each LogRecord at emit time."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not getattr(record, "request_id", None):
            record.request_id = get_request_id()
        return True


def configure_logging() -> logging.Logger:
    """Configure root application logger without duplicate handlers."""
    level_name = os.environ.get("LOG_LEVEL", "INFO").strip().upper()
    level = getattr(logging, level_name, logging.INFO)

    app_logger = logging.getLogger("devstack_advisor")
    app_logger.setLevel(level)
    app_logger.propagate = False

    if not any(isinstance(f, RequestIdFilter) for f in app_logger.filters):
        app_logger.addFilter(RequestIdFilter())

    formatter: logging.Formatter = (
        JsonLogFormatter() if resolve_log_format() == "json" else ReadableDevFormatter()
    )

    if app_logger.handlers:
        for existing in app_logger.handlers:
            existing.setFormatter(formatter)
    else:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(formatter)
        app_logger.addHandler(handler)

    return app_logger


def scrub_sentry_event(event: dict[str, Any], hint: dict[str, Any] | None = None) -> dict[str, Any]:
    """Remove PII, headers, cookies, query strings, bodies, and secrets before sending to Sentry."""
    req = event.get("request")
    if isinstance(req, dict):
        req.pop("data", None)
        req.pop("cookies", None)
        req.pop("query_string", None)
        headers = req.get("headers")
        if isinstance(headers, dict):
            req["headers"] = {
                k: ("[REDACTED]" if _is_sensitive_key(k) else redact_text(str(v)))
                for k, v in headers.items()
            }

    event.pop("user", None)

    for section in ("extra", "contexts"):
        data = event.get(section)
        if isinstance(data, dict):
            event[section] = redact_mapping(data)

    exc_values = event.get("exception", {}).get("values")
    if isinstance(exc_values, list):
        for exc_item in exc_values:
            if isinstance(exc_item, dict) and isinstance(exc_item.get("value"), str):
                exc_item["value"] = redact_text(exc_item["value"])

    return event


_sentry_initialized = False


def is_sentry_configured() -> bool:
    return bool(os.environ.get("SENTRY_DSN", "").strip()) and sentry_sdk is not None


def _parse_sample_rate(raw: str | None) -> float:
    if not raw:
        return 0.0
    try:
        value = float(raw)
    except ValueError:
        return 0.0
    return max(0.0, min(1.0, value))


def init_error_monitoring(logger: logging.Logger | None = None) -> bool:
    """Initialize Sentry SDK from environment variables. Safe no-op when SENTRY_DSN is absent."""
    global _sentry_initialized
    log = logger or logging.getLogger("devstack_advisor")
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        _sentry_initialized = False
        log.info("sentry_disabled", extra={"event": "sentry_disabled", "reason": "missing_dsn"})
        return False

    if sentry_sdk is None:
        _sentry_initialized = False
        log.warning("sentry_unavailable", extra={"event": "sentry_unavailable", "reason": "sdk_not_installed"})
        return False

    try:
        sentry_sdk.init(
            dsn=dsn,
            environment=get_environment(),
            release=get_release(),
            send_default_pii=False,
            include_local_variables=False,
            traces_sample_rate=_parse_sample_rate(os.environ.get("SENTRY_TRACES_SAMPLE_RATE")),
            before_send=scrub_sentry_event,  # type: ignore[arg-type]
            integrations=[
                StarletteIntegration(),
                FastApiIntegration(),
            ],
        )
        sentry_sdk.set_tag("service", get_service_name())
        _sentry_initialized = True
        log.info("sentry_initialized", extra={"event": "sentry_initialized"})
        return True
    except Exception as exc:  # pragma: no cover - defensive guard against malformed DSN
        _sentry_initialized = False
        log.warning(
            "sentry_init_failed",
            extra={"event": "sentry_init_failed", "error_type": type(exc).__name__},
        )
        return False


def capture_exception(exc: BaseException, request_id: str | None = None) -> None:
    """Capture an unexpected exception in Sentry if initialized, attaching request correlation."""
    if not _sentry_initialized or sentry_sdk is None:
        return
    with sentry_sdk.push_scope() as scope:
        scope.set_tag("service", get_service_name())
        rid = request_id or get_request_id()
        if rid and rid != "-":
            scope.set_tag("request_id", rid)
        sentry_sdk.capture_exception(exc)
