# DevStack Advisor — TensorPass AI Connect + FastAPI MCP Demo

A standalone portfolio demo pairing a **Next.js App Router** frontend (`@tensorpass/aiconnect` + `@tensorpass/aiconnect-react` `v0.1.30`) with a **Python FastAPI** stateless MCP server (`POST /mcp`).

- **Live Demo:** https://aiconnect-fastapi-mcp-demo.vercel.app
- **Backend Health:** https://aiconnect-fastapi-mcp-api.onrender.com/health
- **Ownership:** Independent technical project built by [Shahid Hasan Shovu](https://github.com/mrshanshuvo) for a TensorPass AI Connect evaluation.

Visitors browse curated engineering stacks and ask the AI assistant to **search, compare, estimate monthly hosting costs, or generate launch checklists** — running on **each visitor's own AI account** with zero server-side LLM API keys.

## MCP Tools (Read-Only)

| Tool | Purpose |
| --- | --- |
| `search_stacks` | Filter curated architecture blueprints by query, category, or language |
| `compare_stacks` | Side-by-side tradeoffs, complexity, and hosting profile comparison |
| `estimate_monthly_cost` | Indicative starter monthly hosting estimates (excludes LLM token costs) |
| `get_migration_checklist` | Practical launch and production readiness checklist per stack |

## Architecture

```text
Browser (AI Wallet or TensorPass / OpenRouter)
   │
   ├── GET  /api/stacks ──► Next.js rewrite ──► FastAPI /api/stacks
   └── POST /api/mcp    ──► Next.js rewrite ──► FastAPI /mcp (stateless JSON-RPC 2.0 / SSE)
                                                   ├── search_stacks
                                                   ├── compare_stacks
                                                   ├── estimate_monthly_cost
                                                   └── get_migration_checklist
```

- **Same-origin proxy:** `next.config.ts` proxies `/api/mcp` and `/api/stacks` to `BACKEND_URL` so the browser needs zero CORS configuration.
- **Shared guard policy:** `frontend/lib/chatPolicy.ts` defines the client `GuardPolicy`, mirrored by `DENY_PATTERNS` on the FastAPI MCP server so internal tool names never leak.
- **Stateless MCP safety:** 16 KB body cap (`413`), 60 req/min per-IP sliding-window rate limiter (`429` + `Retry-After`), `405` on `GET`/`DELETE`, and explicit JSON-RPC 2.0 error codes.

## Quick Start

### 1. Backend (FastAPI + MCP)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Run backend tests:
```bash
pytest -v
```

### 2. Frontend (Next.js + AI Connect `0.1.30`)
```bash
cd frontend
cp ../.env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000.

### Environment Variables
See `.env.example`:
- `BACKEND_URL` — FastAPI base URL used by Next.js rewrites (default: `http://127.0.0.1:8000`).
- `ALLOWED_ORIGINS` — Comma-separated CORS allow-list for direct calls to FastAPI.
- `NEXT_PUBLIC_TENSORPASS_SITE_KEY` — Public `tpk_...` site key (optional with AI Wallet / OpenRouter; needed for free answers & TensorPass sign-in). Create with `npx @tensorpass/aiconnect site-key <domain>`.

## CI & Testing
- GitHub Actions (`.github/workflows/ci.yml`) runs backend `pytest -v`, frontend `npm run typecheck`, and production `npm run build` on every push and PR to `main`.

## Limitations
- Rate limiting is in-memory per process (use Redis for multi-replica deployments).
- Cost estimates are indicative starter figures and exclude LLM API tokens for non-BYO-AI stacks.
- Live AI chat replies in the browser require either the **AI Wallet** extension or a TensorPass site key / OpenRouter sign-in.
