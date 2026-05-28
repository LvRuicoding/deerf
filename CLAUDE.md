# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

DeerFlow is a full-stack AI super-agent system built on LangGraph + FastAPI (backend) and Next.js (frontend). It provides thread-based AI conversations with sandbox execution, persistent memory, subagent delegation, MCP integration, and extensible skills/tools.

## Commands

### Full application (from project root)

```bash
make check           # Verify system requirements
make install         # Install all deps (backend + frontend + pre-commit hooks)
make dev             # Start all services (Gateway + Frontend + Nginx on localhost:2026)
make stop            # Stop all services
make config          # First-time config generation (aborts if config.yaml exists)
make config-upgrade  # Merge new fields from config.example.yaml into config.yaml
```

### Backend (from backend/)

```bash
make install            # uv sync
make dev                # Gateway with hot-reload (port 8001)
make test               # pytest tests/ -v
make test-blocking-io   # Strict blocking-IO runtime gate
make lint               # ruff check + format check
make format             # ruff fix + format

# Single test file
PYTHONPATH=. uv run pytest tests/test_<feature>.py -v
```

### Frontend (from frontend/)

```bash
pnpm dev          # Dev server with Turbopack (localhost:3000)
pnpm build        # Production build (needs BETTER_AUTH_SECRET env var)
pnpm check        # ESLint + tsc --noEmit
pnpm lint         # ESLint only
pnpm typecheck    # tsc --noEmit
pnpm test         # Vitest unit tests
pnpm test:e2e     # Playwright E2E tests (Chromium)
pnpm format       # Prettier check
pnpm format:write # Prettier fix
```

### Pre-commit validation order

1. Backend: `cd backend && make lint && make test`
2. Frontend: `cd frontend && pnpm lint && pnpm typecheck`
3. Frontend build (if UI/env/auth changes): `BETTER_AUTH_SECRET=local-dev-secret pnpm build`

## Architecture

```
nginx (port 2026)
├── /api/langgraph/* → Gateway embedded runtime (port 8001), rewritten to /api/*
├── /api/*           → Gateway REST API (port 8001)
└── /*               → Frontend (port 3000)
```

### Backend: Two-Layer Split

The backend enforces a strict dependency boundary (tested in CI by `test_harness_boundary.py`):

- **Harness** (`backend/packages/harness/deerflow/`): Publishable agent framework. Import as `deerflow.*`. Contains agents, sandbox, tools, MCP, models, skills, config, memory, runtime.
- **App** (`backend/app/`): Application layer. Import as `app.*`. Contains FastAPI gateway and IM channel integrations.

Rule: App imports deerflow. Deerflow never imports app.

Key backend paths:
- `packages/harness/deerflow/agents/lead_agent/` — Main agent entry point
- `packages/harness/deerflow/agents/middlewares/` — Middleware components in strict order (now includes `InputFilterMiddleware`, `OutputFilterMiddleware`, and `GraphRAGMiddleware`)
- `packages/harness/deerflow/sandbox/` — Abstract sandbox with local/Docker providers
- `packages/harness/deerflow/runtime/` — RunManager, StreamBridge, checkpointer
- `packages/harness/deerflow/client.py` — Embedded Python client (DeerFlowClient)
- `packages/harness/deerflow/dag/` — LLM-planned DAG of tasks, topological scheduler, subagent dispatch (`plan_and_execute_dag` tool)
- `packages/harness/deerflow/graphrag/` — Per-user knowledge graph store + extraction + retrieval middleware
- `packages/harness/deerflow/pipeline/` — Extensible stage registry (`InputFilter`, `GraphRAGUpdate`, `DAGPlanner`, `OutputFilter`) + review point manager
- `packages/harness/deerflow/user_config/` — Per-user filter rules + preferences (`pipeline_config.json` under each user dir)
- `app/gateway/routers/` — FastAPI route modules
- `app/channels/` — IM integrations (Slack, Telegram, Feishu, DingTalk, Discord)

### Per-User Personalization (decentralized)

DeerFlow gives every authenticated user an isolated profile that controls how the agent treats their input and output:

- **Per-user filter rules** (`packages/harness/deerflow/user_config/`)
  - `FilterRule` (input) and `OutputRule` (output) — each carries `name`, `description`, `action` (`reject`/`rewrite`/`flag` for input, `rewrite`/`redact`/`flag`/`block` for output), and `priority`. Rules are evaluated by a lightweight LLM-backed filter sub-agent.
  - Persisted at `{base_dir}/users/{user_id}/pipeline_config.json`. The cache is keyed by `user_id` so accounts never share state.
- **`UserPreferences`** — `language`, `verbosity`, `dag_auto_approve` (default `False` means each DAG plan creates a review point), `graphrag_enabled` (default `True`), `max_concurrent_tasks` (caps `plan_and_execute_dag`'s `max_concurrency`).
- **Gateway endpoints** (`/api/user-config`):
  - `GET /` → full config
  - `PUT /` → replace all
  - `PATCH /preferences`
  - `PUT|POST|DELETE /input-rules[/{id}]`
  - `PUT|POST|DELETE /output-rules[/{id}]`

### DAG Task Planning (`packages/harness/deerflow/dag/`)

The lead agent can decompose complex goals into a directed acyclic graph of sub-tasks. The DAG tool is gated together with the `task` tool behind `subagent_enabled`.

- **`plan_dag(goal, context)`** — calls the planner LLM, expects a strict JSON object with `nodes` (each with `id`, `description`, `agent_type`, `prompt`, `dependencies`). The returned `TaskDAG` is validated against unknown dependencies and cycles.
- **`topological_layers(dag)`** — Kahn's algorithm. Returns a list of layers; tasks in one layer can run in parallel.
- **`execute_dag(dag, dispatch_fn, max_concurrency=3, on_progress=...)`** — runs each layer with an `asyncio.Semaphore`. If a layer fails, `_mark_downstream_skipped` cascades `SKIPPED` to all transitive dependants; `run_task` honours the cascade by early-returning when it sees `SKIPPED`.
- **`dispatch_to_subagent`** — delegates each node to a real subagent via `SubagentExecutor` (off the event loop via `asyncio.to_thread`). The node's `agent_type` resolves through `get_subagent_config`; unknown types raise `ValueError`. Failed subagents propagate as `RuntimeError`.
- **`plan_and_execute_dag` tool** — registered in `get_available_tools` when `subagent_enabled=True`. Honours `UserPreferences.dag_auto_approve`: when `False`, it creates a `ReviewPointType.DAG_PLAN` review and blocks for the user's decision (timeout 300s → auto-approve).
- **Gateway endpoints** (`/api/dag`): `POST /plan`, `POST /execute`.

### GraphRAG Per-User Knowledge Graph (`packages/harness/deerflow/graphrag/`)

- **Storage** (`store.py`): JSON file at `{base_dir}/users/{user_id}/graphrag.json`. CRUD for entities/relations, cached in-process, mutation increments a `version` counter. Subgraph queries do N-hop BFS.
- **Indexer** (`indexer.py`): LLM-based extraction of entities + relations from conversation text. Defensive — bad JSON returns `[], []` rather than raising.
- **Retriever** (`retriever.py`): `retrieve_context(user_id, query)` returns a `<knowledge-graph>...</knowledge-graph>` block ready for prompt injection.
- **`GraphRAGMiddleware`**:
  - `before_agent` — finds the latest `HumanMessage`, augments it with retrieved subgraph context if `UserPreferences.graphrag_enabled`.
  - `after_agent` — fires a background daemon thread to extract entities/relations from the last 4 messages and append them to the store. Failures are logged but do not block the run.
- **Gateway endpoints** (`/api/graphrag`): `GET /`, `POST /search`, `POST /subgraph`, `POST /entities`, `POST /relations`, `DELETE /entities/{id}`, `DELETE /`.

### Pipeline Registry (extensibility) (`packages/harness/deerflow/pipeline/`)

The registry composes async stages with `name`, `enabled`, `process(ctx)`. Built-in stages: `InputFilterStage`, `GraphRAGUpdateStage`, `DAGPlannerStage`, `OutputFilterStage`. Custom stages can be inserted via `register(stage, after=...|before=...)`. Errors in one stage are captured into `ctx.stage_results` without aborting the rest; `ctx.should_stop=True` halts execution.

- **Gateway endpoints** (`/api/pipeline`): `GET /stages`, `POST /run`.

### Review Points (human-in-the-loop) (`packages/harness/deerflow/pipeline/review.py`)

`ReviewPointManager` exposes async `create_review_point`, `wait_for_review` (300s default timeout), `submit_review`, `cancel_review` (auto-approves), `get_pending_reviews`. The frontend or an automation can list pending reviews per user/thread and submit `{approve|reject|modify|skip}`.

- **Gateway endpoints** (`/api/reviews`): `GET /`, `POST /{id}/submit`, `POST /{id}/cancel`.

### Frontend

Next.js 16 App Router with React 19, TypeScript 5.8, Tailwind CSS 4, pnpm 10.26.2.

Key frontend paths:
- `src/app/` — App Router routes
- `src/components/ui/` — Shadcn UI primitives (generated, lint-ignored)
- `src/components/workspace/` — Chat page components
- `src/core/` — Business logic (threads, api, artifacts, memory, skills, settings)
- `src/core/api/` — LangGraph SDK client singleton
- `src/core/threads/` — Thread streaming and state management
- `tests/unit/` — Vitest tests mirroring src/ layout
- `tests/e2e/` — Playwright tests with mocked backend via page.route()

Data flow: User input → thread hooks → LangGraph SDK streaming → TanStack Query state → component render.

### Configuration

- `config.yaml` (project root, gitignored) — Main app config. Copy from `config.example.yaml`.
- `extensions_config.json` (project root) — MCP servers and skills enabled state.
- Config values starting with `$` are resolved as environment variables.
- Config hot-reloads on request for most fields; infrastructure fields (database, checkpointer, sandbox provider) require restart.

### Skills

Located in `skills/public/` (committed) and `skills/custom/` (gitignored). Each skill is a directory with a `SKILL.md` file containing YAML frontmatter.

## Tech Stack

| Layer | Stack |
|-------|-------|
| Backend runtime | Python 3.12+, LangGraph, LangChain, FastAPI, uvicorn |
| Backend deps | uv (workspace: `packages/harness`) |
| Backend lint | ruff (line length 240) |
| Frontend | Next.js 16, React 19, TypeScript 5.8, Tailwind CSS 4 |
| Frontend deps | pnpm 10.26.2 |
| Frontend lint | ESLint + Prettier |
| Frontend state | TanStack Query + React context + localStorage |
| Frontend UI | Shadcn/Radix UI + Lucide icons |
| Testing | pytest (backend), Vitest (frontend unit), Playwright (frontend E2E) |
| Docs/content | Nextra (bilingual: en, zh) |

## Code Style

**Backend**: ruff-formatted, 240 char line length, double quotes, type hints throughout. Import convention: `from deerflow.x import y` for harness, `from app.x import y` for app layer.

**Frontend**: ESLint + Prettier with Tailwind plugin. Enforced import ordering (builtin → external → internal), inline type imports (`import { type Foo }`). Path alias `@/*` → `src/*`. Use `cn()` from `@/lib/utils` for conditional classes. Don't manually edit `src/components/ui/` or `src/components/ai-elements/` (generated from registries).

## Gotchas

- `BETTER_AUTH_SECRET` is required for frontend production builds. Set it or use `SKIP_ENV_VALIDATION=1`.
- Backend tests assume a default user context unless marked `@pytest.mark.no_auto_user`.
- The `deerflow.subagents.executor` module is mocked in `tests/conftest.py` to avoid circular imports.
- Frontend env validation (`src/env.js`) runs at build time. Skip with `SKIP_ENV_VALIDATION=1`.
- `make config` is non-idempotent — it aborts if config already exists.
