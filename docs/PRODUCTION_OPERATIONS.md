# Production Operations — DevStack Advisor

Operational architecture, observability, failure handling, deployment, and incident response guide for **DevStack Advisor** (`aiconnect-fastapi-mcp-demo`).

> **Scope note:** This document clearly distinguishes **implemented** capabilities in this repository from **manual configuration** or **recommended future improvements**.

---

## 1. Architecture Overview

DevStack Advisor pairs a Next.js App Router frontend (deployed on **Vercel**) with a stateless Python FastAPI MCP server (deployed on **Render**). Visitors browse a curated catalog of engineering stacks and run read-only MCP tools (`search_stacks`, `compare_stacks`, `estimate_monthly_cost`, `get_migration_checklist`) via **TensorPass AI Connect** using their own AI account, with zero server-side LLM API keys.

### Production Services

| Service | Host | Production URL |
| --- | --- | --- |
| Frontend (`devstack-advisor-web`) | Vercel (`prj_RAMd20YYrrg4cJlK9OVXwKhLrHUg`) | https://aiconnect-fastapi-mcp-demo.vercel.app |
| Backend (`devstack-advisor-mcp`) | Render (`srv-dcptvph42hec739bfgj0`, free tier) | https://aiconnect-fastapi-mcp-api.onrender.com |

### Deployment Diagram

```mermaid
flowchart LR
  User["Visitor Browser"]
  TP["TensorPass AI Connect / AI Wallet / OpenRouter"]
  Vercel["Vercel: Next.js 16 App Router<br/>devstack-advisor-web"]
  Render["Render: FastAPI Stateless MCP<br/>devstack-advisor-mcp"]
  Catalog["In-Memory Stack Catalog<br/>(backend/app/catalog.py)"]
  Sentry["Sentry (mrshanshuvo.sentry.io)<br/>devstack-advisor-api & devstack-advisor-web"]

  User -->|"HTTPS /"| Vercel
  User -->|"GET /api/stacks"| Vercel
  User -->|"POST /api/mcp"| Vercel
  User -.->|"BYO-AI Inference"| TP
  Vercel -->|"Next.js rewrite<br/>GET /api/stacks"| Render
  Vercel -->|"Next.js rewrite<br/>POST /mcp"| Render
  Render --> Catalog
  Vercel -.->|"Client & server errors<br/>when DSN configured"| Sentry
  Render -.->|"Unhandled exceptions<br/>when SENTRY_DSN configured"| Sentry
```

---

## 2. Request & Data Flow (`search_stacks` Workflow)

1. Visitor loads `https://aiconnect-fastapi-mcp-demo.vercel.app`.
2. **Catalog view:** `StackCatalog` calls `GET /api/stacks` (with optional `category` / `keyword` filters). Vercel rewrites `/api/stacks` to Render's FastAPI `GET /api/stacks` with a 15-second client `AbortController` timeout.
3. **MCP workflow (`search_stacks`):**
   - The visitor (or AI Connect client) sends a JSON-RPC 2.0 `POST /api/mcp` request with `method: "tools/call"`, `params.name: "search_stacks"`, and optional filters (`category`, `language`, `max_monthly_cost_usd`, `keyword`).
   - Vercel proxies the request to Render `POST /mcp`.
   - FastAPI middleware validates/sanitizes `X-Request-ID` (or `X-Correlation-ID`), or generates a new UUID4.
   - Rate limiter enforces 60 req/min/IP (sliding window, in-memory) and a 16 KB body limit.
   - `handle_mcp_message()` dispatches `search_stacks` against the curated in-memory catalog and passes the serialized output through `DENY_PATTERNS` so internal tool names never leak into results.
   - FastAPI returns JSON (or SSE `text/event-stream` if requested) with the `X-Request-ID` response header.
   - Structured logs emit `mcp_message_handled` (method + tool name only, never arguments or prompts) and `http_request` (method, route template, status code, duration in ms, request ID).

---

## 3. Environment Variables

Never commit real secrets, tokens, or DSNs to Git.

| Variable | Service | Required | Purpose |
| --- | --- | --- | --- |
| `ALLOWED_ORIGINS` | Render (Backend) | Yes | Comma-separated CORS allow-list for direct calls to FastAPI. |
| `APP_ENV` | Render (Backend) | No | Deployment environment name (defaults to `production` when `RENDER` is set, else `development`). |
| `LOG_LEVEL` | Render (Backend) | No | Python log level (`INFO` default). |
| `LOG_FORMAT` | Render (Backend) | No | `json` (default in production) or `text` (default in development). |
| `SENTRY_DSN` | Render (Backend) | Optional | Sentry project DSN for backend exception capture. Safe no-op when unset. |
| `SENTRY_TRACES_SAMPLE_RATE` | Render (Backend) | No | Sentry performance trace sample rate (`0.0` default). |
| `APP_RELEASE` | Render (Backend) | No | Release override; falls back to `RENDER_GIT_COMMIT` (short SHA). |
| `BACKEND_URL` | Vercel (Frontend) | Yes | FastAPI base URL used by `next.config.ts` rewrites (defaults to `http://127.0.0.1:8000` locally). |
| `NEXT_PUBLIC_TENSORPASS_SITE_KEY` | Vercel (Frontend) | Optional | Public `tpk_...` site key for TensorPass free answers / sign-in. |
| `NEXT_PUBLIC_SENTRY_DSN` | Vercel (Frontend) | Optional | Public Sentry DSN for browser/Next.js error capture. Safe no-op when unset. |
| `NEXT_PUBLIC_APP_ENV` | Vercel (Frontend) | No | Frontend environment tag override; falls back to `NEXT_PUBLIC_VERCEL_ENV` / `NODE_ENV`. |

---

## 4. Structured Logging & Request Correlation

### Implemented Format

- **Backend (`backend/app/observability.py`):** Emits single-line JSON to `stdout` in production (`LOG_FORMAT=json`) and human-readable text in local development.
- **Fields on HTTP request logs (`event: "http_request"`):**
  - `timestamp` (UTC ISO-8601 ending in `Z`)
  - `level` (`INFO` for 2xx/3xx, `WARNING` for 4xx, `ERROR` for 5xx)
  - `service` (`devstack-advisor-mcp`)
  - `environment` (`production` / `development`)
  - `release` (short commit SHA when `APP_RELEASE` or `RENDER_GIT_COMMIT` is set)
  - `logger` (`devstack_advisor`)
  - `event` (`http_request`, `mcp_message_handled`, `rate_limit_exceeded`, `unhandled_exception`, etc.)
  - `request_id` (validated `X-Request-ID` / `X-Correlation-ID` matching `^[A-Za-z0-9._:-]{1,64}$`, or generated UUID4)
  - `method`, `route` (route template or path **without** query string), `status_code`, `duration_ms`
  - `mcp_method`, `mcp_tool` (only on MCP events; **never** arguments or user prompts)
  - `exception` (redacted stack trace only on `unhandled_exception`)
- **Privacy & Redaction:**
  - Query strings, request bodies, full user prompts, and tool arguments are never logged.
  - Keys containing `authorization`, `cookie`, `token`, `api_key`, `secret`, `password`, `dsn`, `prompt`, or `body` are replaced with `[REDACTED]`.
  - Regex scrubbing masks `Bearer ...` headers, URLs with embedded credentials, Sentry DSNs, and common token prefixes (`tpk_`, `sk-`, `ghp_`, `gho_`, `sntrys_`).
- **Frontend (`frontend/lib/logger.ts`):** Emits structured JSON in production and readable logs in development for catalog fetch errors/timeouts and React error boundaries (`app/error.tsx`, `app/global-error.tsx`).

### How to Investigate a Failed Request

1. Grab the `X-Request-ID` response header (or the `ref:` / `Reference ID:` shown in the UI error banner).
2. In Render Logs for `aiconnect-fastapi-mcp-api`, filter by the exact `request_id` value.
3. Inspect the matching `http_request`, `mcp_message_handled`, or `unhandled_exception` JSON entries to see `route`, `status_code`, `duration_ms`, and `error_type`.
4. If Sentry is configured, search by tag `request_id:<id>` to view the correlated stack trace and release SHA.

---

## 5. Error Monitoring (Sentry)

### Current Status

| Layer | Status | Details |
| --- | --- | --- |
| **Code integration** | Implemented | `sentry-sdk[fastapi]` (backend) + `@sentry/nextjs` (frontend) with PII/header/body scrubbing |
| **Backend DSN (`SENTRY_DSN`)** | **Configured** | Set in Render (`aiconnect-fastapi-mcp-api`); `GET /health/ready` reports `error_monitoring.configured: true` |
| **Frontend DSN (`NEXT_PUBLIC_SENTRY_DSN`)** | **Configured** | Set in Vercel (`aiconnect-fastapi-mcp-demo`, `production`, type `config`) |
| **Backend event delivery** | **Verified** | Safe `capture_message` event `8465f2374cd14258af41e30575b2c741` confirmed in `devstack-advisor-api` (`environment=production`, `release=40c0adc3df95`, `request_id=sentry-verify-backend-001`, no PII/body) |
| **Frontend event delivery** | **Verified** | Safe `capture_message` event `7dd08d76751f4ec3bd81f55059780832` confirmed in `devstack-advisor-web` (`environment=production`, `release=40c0adc3df95`, `request_id=sentry-verify-frontend-001`, no PII/body) |
| **Alert rules** | Manual check recommended | Legacy `/rules/` API returned `404` on this Sentry org; verify default new-issue email notifications in Sentry UI (`Alerts`) |

- **Backend:** Uses `sentry-sdk[fastapi]` initialized during FastAPI lifespan (`init_error_monitoring`).
  - Configured exclusively via `SENTRY_DSN` (optional `SENTRY_TRACES_SAMPLE_RATE`, `APP_ENV`, `APP_RELEASE`).
  - `send_default_pii=False`, `include_local_variables=False`.
  - `before_send` hook (`scrub_sentry_event`) strips `user`, `request.data`, `request.cookies`, `request.query_string`, sensitive headers, and token/DSN patterns.
  - `capture_exception()` attaches `service` and `request_id` tags on unexpected errors. Expected 4xx client errors are **not** sent to Sentry.
- **Frontend:** Uses `@sentry/nextjs` via `instrumentation.ts` (server), `instrumentation-client.ts` (browser), `app/error.tsx`, and `app/global-error.tsx`.
  - Configured exclusively via `NEXT_PUBLIC_SENTRY_DSN` (or server `SENTRY_DSN`).
  - Uses `scrubFrontendSentryEvent` to strip PII, cookies, query strings, request bodies, and sensitive headers, with `tracesSampleRate: 0`.
- **Safe when unconfigured:** Both backend and frontend cleanly no-op when no DSN is present, so local development, CI, and tests never fail or transmit test exceptions.

---

## 6. Health Checks & Failure Scenarios

### Health Endpoints

| Endpoint | Type | Checks Performed | Status Codes |
| --- | --- | --- | --- |
| `GET /health` | Compatibility health check | Returns service name and catalog count (used by Render `healthCheckPath`) | `200` |
| `GET /health/live` | Liveness probe | Confirms process is alive and serving HTTP | `200` |
| `GET /health/ready` | Readiness probe | Verifies in-memory `STACKS` catalog is non-empty and reports whether Sentry is configured (does **not** fake external checks) | `200` ready / `503` not ready |

### Failure Scenarios

| Scenario | Expected Behavior |
| --- | --- |
| **Render free-tier cold start / backend slow** | First request can take ~15–20s. Frontend `StackCatalog` uses a 15s `AbortController` timeout and displays a clear retryable message instead of hanging indefinitely. |
| **Backend unavailable / 5xx** | Frontend catches non-OK responses, reads `X-Request-ID`, logs a structured event, and displays a safe message with the reference ID. |
| **Unexpected backend exception** | Global handler logs `unhandled_exception` with redacted stack trace and `request_id`, reports to Sentry (if configured), and returns `{"error": "Internal server error", "request_id": "..."}` with HTTP `500` — zero stack traces exposed to clients. |
| **Invalid JSON / oversized body / wrong method on `/mcp`** | Returns explicit JSON-RPC / HTTP `400`, `413`, or `405` (`Allow: POST`), logged at `WARNING` (not `ERROR`). |
| **Rate limit exceeded on `/mcp`** | Returns `429 Too Many Requests` with `Retry-After` header, logged at `WARNING`. |
| **Sentry unreachable or invalid DSN** | Backend initialization catches exceptions and logs `sentry_init_failed` without printing the DSN; application serving continues unaffected. |

---

## 7. Operational Decisions & Trade-Offs

- **Zero outbound backend dependencies:** The FastAPI server uses a curated in-memory catalog (`catalog.py`), keeping latency predictable and eliminating upstream database/LLM failure modes on the server.
- **No automatic backend retries:** Because there are no outbound backend API calls, server-side retries are unnecessary. Client-side reads fail safely with a 15s timeout so users are not stuck waiting during outages.
- **In-memory rate limiting:** Simple and zero-infra for a single Render instance; trade-off is that counters reset on restart and do not share state across multiple replicas.
- **Privacy-first logging:** Excluding query strings, request bodies, and MCP arguments reduces debugging visibility slightly compared to full payload logging, in exchange for preventing leakage of user prompts or tokens.
- **Tracing disabled by default (`SENTRY_TRACES_SAMPLE_RATE=0.0`):** Avoids unexpected Sentry quota usage while still capturing unhandled exceptions when a DSN is configured.

---

## 8. Deployment, Smoke Checks, Rollback & Incident Response

### Deployment Procedure
1. Ensure all checks pass locally and in GitHub Actions (`.github/workflows/ci.yml`):
   - Backend: `pytest -v`
   - Frontend: `npm run typecheck`, `npm test`, `npm run build`
2. Push to `main` (auto-deploys Render `aiconnect-fastapi-mcp-api` and Vercel `aiconnect-fastapi-mcp-demo`), or trigger via `render deploys create` / `vercel --prod`.

### Post-Deployment Smoke Checks
1. `GET https://aiconnect-fastapi-mcp-api.onrender.com/health` → `200`, `X-Request-ID` present.
2. `GET https://aiconnect-fastapi-mcp-api.onrender.com/health/ready` → `200`, `status: "ready"`.
3. `GET https://aiconnect-fastapi-mcp-demo.vercel.app/api/stacks` → `200`, `count >= 8`, `X-Request-ID` present.
4. `POST https://aiconnect-fastapi-mcp-demo.vercel.app/api/mcp` with `tools/call` `search_stacks` → `200`, matching stack JSON returned, `X-Request-ID` present.
5. Verify Render logs contain JSON `http_request` and `mcp_message_handled` entries with the same `request_id`.

### Rollback Procedure
- **Vercel:** In Vercel Dashboard (or `vercel rollback`), promote the previous ready production deployment.
- **Render:** In Render Dashboard → Deploys (or `render deploys`), roll back to the previous healthy commit SHA, or revert the commit on `main` and push.

### Incident-Response Checklist
1. Confirm scope using `/health/live`, `/health/ready`, and frontend `/api/stacks`.
2. Collect an affected `X-Request-ID` from browser DevTools or error banner.
3. Search Render structured logs and (if enabled) Sentry by `request_id`.
4. Check recent deploys on Vercel/Render and verify environment variable names (never paste values into tickets).
5. Mitigate (rollback or disable offending change), then re-run smoke checks.
6. Record root cause and follow-up action in the repository issue tracker.

---

## 9. Known Limitations & Remaining Manual Configuration

### Manual Configuration Required
- **Sentry backend monitoring:** Create a Sentry Python/FastAPI project and set `SENTRY_DSN` in Render → `aiconnect-fastapi-mcp-api` → Environment.
- **Sentry frontend monitoring:** Create a Sentry Next.js project (or reuse with separate environment/tag) and set `NEXT_PUBLIC_SENTRY_DSN` in Vercel → `aiconnect-fastapi-mcp-demo` → Settings → Environment Variables, then redeploy.
- **Optional alerting:** Configure Sentry alert rules (e.g., new issue or spike in `environment:production`) after DSNs are connected.

### Known Limitations & Future Improvements
- Rate limiter is in-memory per process (recommended future upgrade: Redis for multi-replica deployments).
- Render free tier sleeps after inactivity, causing ~15–20s cold-start latency on the first request.
- No log aggregation sink or retention policy beyond Render's built-in log retention (recommended: log drain to Grafana Loki, Datadog, or Better Stack).
- Frontend tests currently cover logging/redaction helpers; component integration tests (e.g., Vitest/Playwright) are a recommended future improvement.
