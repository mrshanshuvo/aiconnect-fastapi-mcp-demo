"""Curated catalog of production engineering stacks for DevStack Advisor."""

from __future__ import annotations

from typing import Any

CATEGORIES = ("Full-Stack", "AI / LLM", "Backend", "Data")

STACKS: list[dict[str, Any]] = [
    {
        "id": "nextjs-fastapi-postgres",
        "name": "Next.js + FastAPI + PostgreSQL",
        "category": "Full-Stack",
        "languages": ["TypeScript", "Python"],
        "summary": "Modern App Router frontend paired with an async typed Python API and relational database.",
        "best_for": "AI-enabled SaaS apps, internal dashboards, and data-heavy web products.",
        "base_monthly_cost_usd": 25,
        "managed_db_cost_usd": 19,
        "cost_per_10k_mau_usd": 22,
        "complexity": "Medium",
        "deployment": ["Vercel", "Render", "Docker Compose"],
        "strengths": [
            "Clean separation of React UI and Python AI/data ecosystem",
            "End-to-end schema safety with Zod + Pydantic v2",
            "Auto-generated OpenAPI docs and fast async I/O",
        ],
        "tradeoffs": [
            "Two runtimes and deployments to coordinate",
            "Requires explicit API contract sync between TS and Python",
        ],
    },
    {
        "id": "nextjs-nestjs-prisma",
        "name": "Next.js + NestJS + Prisma + PostgreSQL",
        "category": "Full-Stack",
        "languages": ["TypeScript"],
        "summary": "Single-language TypeScript monorepo with structured backend modules and type-safe ORM.",
        "best_for": "Multi-tenant B2B SaaS teams standardizing on TypeScript end-to-end.",
        "base_monthly_cost_usd": 28,
        "managed_db_cost_usd": 19,
        "cost_per_10k_mau_usd": 20,
        "complexity": "Medium",
        "deployment": ["Vercel", "Railway", "Docker"],
        "strengths": [
            "Shared TypeScript types across frontend and backend",
            "Strong dependency injection and modular architecture",
            "Excellent testing ergonomics with Jest/Vitest",
        ],
        "tradeoffs": [
            "Heavier boilerplate for very small MVPs",
            "Less native ecosystem for ML/data-science libraries",
        ],
    },
    {
        "id": "react-django-drf",
        "name": "React + Django REST Framework + PostgreSQL",
        "category": "Full-Stack",
        "languages": ["TypeScript", "Python"],
        "summary": "Batteries-included Python backend with admin panel, ORM, and React SPA frontend.",
        "best_for": "Content-rich platforms, marketplaces, and teams needing rapid admin workflows.",
        "base_monthly_cost_usd": 22,
        "managed_db_cost_usd": 15,
        "cost_per_10k_mau_usd": 24,
        "complexity": "Low-Medium",
        "deployment": ["Render", "Fly.io", "Docker"],
        "strengths": [
            "Built-in auth, migrations, and Django admin save weeks",
            "Mature security defaults (CSRF, SQLi, XSS)",
            "Huge library ecosystem for billing, Celery, and GIS",
        ],
        "tradeoffs": [
            "Sync-first defaults require extra care for high-concurrency streaming",
            "More opinionated conventions than FastAPI",
        ],
    },
    {
        "id": "aiconnect-mcp-byoa",
        "name": "AI Connect + Stateless MCP Server (BYO-AI)",
        "category": "AI / LLM",
        "languages": ["TypeScript", "Python"],
        "summary": "Zero-inference-cost website AI where visitors connect their own ChatGPT/Claude/Gemini account via TensorPass.",
        "best_for": "Docs sites, product advisors, marketplaces, and indie SaaS avoiding API token bills.",
        "base_monthly_cost_usd": 7,
        "managed_db_cost_usd": 0,
        "cost_per_10k_mau_usd": 5,
        "complexity": "Low",
        "deployment": ["Vercel", "Cloudflare", "Render"],
        "strengths": [
            "Zero per-token LLM bill and zero provider API keys on the server",
            "Site retains full control of data and tools through MCP",
            "Built-in prompt/answer/tool-result guards",
        ],
        "tradeoffs": [
            "Visitors without AI Wallet rely on free-tier availability or sign-in",
            "Tool calls execute from the browser, requiring strict rate limiting & CORS/origin hygiene",
        ],
    },
    {
        "id": "fastapi-rag-pgvector",
        "name": "FastAPI + pgvector RAG Pipeline",
        "category": "AI / LLM",
        "languages": ["Python"],
        "summary": "Self-hosted semantic search and retrieval-augmented generation using Postgres + pgvector.",
        "best_for": "Private enterprise knowledge bases requiring cited answers over internal documents.",
        "base_monthly_cost_usd": 35,
        "managed_db_cost_usd": 25,
        "cost_per_10k_mau_usd": 65,
        "complexity": "High",
        "deployment": ["Render", "AWS ECS", "Docker"],
        "strengths": [
            "Single database for relational metadata and vector embeddings",
            "Full control over chunking, hybrid search, and citations",
            "Easy to expose as an MCP tool server",
        ],
        "tradeoffs": [
            "Higher infra and embedding/LLM token cost",
            "Requires evaluation pipeline to catch retrieval drift",
        ],
    },
    {
        "id": "fastapi-celery-redis",
        "name": "FastAPI + Celery + Redis Workers",
        "category": "Backend",
        "languages": ["Python"],
        "summary": "High-throughput API paired with durable background job queues for async workflows.",
        "best_for": "Report generation, scheduled scraping, webhooks, and multi-step automation.",
        "base_monthly_cost_usd": 30,
        "managed_db_cost_usd": 19,
        "cost_per_10k_mau_usd": 18,
        "complexity": "Medium",
        "deployment": ["Render", "Railway", "Docker Compose"],
        "strengths": [
            "Keeps API latency low while offloading heavy work",
            "Mature retry, backoff, and scheduling semantics",
            "Horizontal worker scaling independent of web tier",
        ],
        "tradeoffs": [
            "Extra operational moving parts (broker + worker processes)",
            "Needs idempotency keys and dead-letter monitoring",
        ],
    },
    {
        "id": "node-express-postgres-lite",
        "name": "Node.js + Express + PostgreSQL (Minimal)",
        "category": "Backend",
        "languages": ["TypeScript", "JavaScript"],
        "summary": "Lightweight, unopinionated HTTP service for small APIs and microservices.",
        "best_for": "Focused API gateways, webhook handlers, and rapid prototyping.",
        "base_monthly_cost_usd": 12,
        "managed_db_cost_usd": 15,
        "cost_per_10k_mau_usd": 14,
        "complexity": "Low",
        "deployment": ["Render", "Fly.io", "Docker"],
        "strengths": [
            "Minimal startup overhead and tiny dependency footprint",
            "Universally understood across JavaScript teams",
            "Simple migration path to Fastify or NestJS later",
        ],
        "tradeoffs": [
            "You must choose validation, logging, and structure yourself",
            "Easy to accumulate inconsistent patterns without conventions",
        ],
    },
    {
        "id": "python-duckdb-etl",
        "name": "Python + DuckDB + Parquet Analytics",
        "category": "Data",
        "languages": ["Python", "SQL"],
        "summary": "Zero-cluster columnar analytics running fast SQL directly over local or S3 Parquet files.",
        "best_for": "Small-to-mid analytics apps, ML feature prep, and cost-efficient reporting.",
        "base_monthly_cost_usd": 15,
        "managed_db_cost_usd": 0,
        "cost_per_10k_mau_usd": 10,
        "complexity": "Low-Medium",
        "deployment": ["Docker", "Modal", "Fly.io"],
        "strengths": [
            "Blazing fast aggregations without provisioning a warehouse",
            "Seamless pandas/Polars interoperability",
            "Very low monthly storage and compute cost",
        ],
        "tradeoffs": [
            "Not designed for high-concurrency transactional writes",
            "Concurrent multi-writer workflows need an external lakehouse/DB",
        ],
    },
]

CHECKLISTS: dict[str, dict[str, list[str]]] = {
    "mvp": {
        "steps": [
            "Define environment variables in .env.example and verify no secrets are committed",
            "Implement input validation (Pydantic / Zod) and health check endpoint",
            "Add basic unit tests covering core happy path and invalid input cases",
            "Containerize or verify clean one-command local startup in README",
            "Deploy single-region preview environment and smoke-test primary user flow",
        ]
    },
    "production": {
        "steps": [
            "Enable structured JSON logging, request IDs, and error tracking",
            "Configure per-IP rate limiting, request body size caps, and strict CORS origins",
            "Automate CI (lint, typecheck, unit tests, dependency audit) on every PR",
            "Set up automated database backups, connection pooling, and zero-downtime migrations",
            "Document rollback procedure, SLO alerts, and secret-rotation schedule",
        ]
    },
}


def get_stack_by_id(stack_id: str) -> dict[str, Any] | None:
    needle = (stack_id or "").strip().lower()
    return next((s for s in STACKS if s["id"] == needle), None)


def search_stacks(
    category: str | None = None,
    language: str | None = None,
    max_monthly_cost_usd: float | None = None,
    keyword: str | None = None,
) -> list[dict[str, Any]]:
    results = STACKS
    if category:
        cat_l = category.strip().lower()
        results = [s for s in results if s["category"].lower() == cat_l]
    if language:
        lang_l = language.strip().lower()
        results = [s for s in results if any(lang_l == x.lower() for x in s["languages"])]
    if max_monthly_cost_usd is not None:
        results = [
            s
            for s in results
            if (s["base_monthly_cost_usd"] + s["managed_db_cost_usd"]) <= max_monthly_cost_usd
        ]
    if keyword:
        kw = keyword.strip().lower()
        results = [
            s
            for s in results
            if kw in s["name"].lower()
            or kw in s["summary"].lower()
            or kw in s["best_for"].lower()
            or any(kw in st.lower() for st in s["strengths"])
        ]
    return results


def compare_stacks(stack_ids: list[str]) -> dict[str, Any]:
    found: list[dict[str, Any]] = []
    missing: list[str] = []
    for sid in stack_ids[:4]:
        st = get_stack_by_id(sid)
        if st:
            found.append(st)
        else:
            missing.append(sid)
    return {
        "compared": [
            {
                "id": s["id"],
                "name": s["name"],
                "category": s["category"],
                "languages": s["languages"],
                "complexity": s["complexity"],
                "starter_total_monthly_usd": s["base_monthly_cost_usd"] + s["managed_db_cost_usd"],
                "strengths": s["strengths"],
                "tradeoffs": s["tradeoffs"],
                "best_for": s["best_for"],
            }
            for s in found
        ],
        "missing_ids": missing,
    }


def estimate_monthly_cost(
    stack_id: str,
    monthly_active_users: int,
    include_managed_db: bool = True,
) -> dict[str, Any] | None:
    st = get_stack_by_id(stack_id)
    if not st:
        return None
    mau = max(0, int(monthly_active_users))
    compute = st["base_monthly_cost_usd"]
    db = st["managed_db_cost_usd"] if include_managed_db else 0
    variable = round((mau / 10_000.0) * st["cost_per_10k_mau_usd"], 2)
    total = round(compute + db + variable, 2)
    return {
        "stack_id": st["id"],
        "stack_name": st["name"],
        "monthly_active_users": mau,
        "include_managed_db": include_managed_db,
        "breakdown_usd": {
            "base_compute": compute,
            "managed_database": db,
            "traffic_scaling": variable,
        },
        "estimated_total_monthly_usd": total,
        "note": "Indicative solo/small-team cloud estimate; LLM token costs excluded for BYO-AI stacks.",
    }


def get_migration_checklist(stack_id: str, target: str = "mvp") -> dict[str, Any] | None:
    st = get_stack_by_id(stack_id)
    if not st:
        return None
    tgt = target.strip().lower()
    if tgt not in CHECKLISTS:
        tgt = "mvp"
    return {
        "stack_id": st["id"],
        "stack_name": st["name"],
        "target": tgt,
        "deployment_options": st["deployment"],
        "checklist": CHECKLISTS[tgt]["steps"],
    }
