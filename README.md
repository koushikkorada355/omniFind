# OmniFind AI — Local Agent

Agentic AI-powered workspace intelligence for the user's authorized local computer. Part of the OmniFind AI universal search platform. Built with Google ADK, MCP, FastAPI, Celery, PostgreSQL + pgvector.

## Architecture

```
User (ADK Web :8000 or API :8001)
        │
   Root Agent (omnifind)
        │  delegates local-workspace tasks
   Local Coordinator
        ├── File Search          — hybrid keyword + semantic search (pgvector)
        ├── Document Intelligence— summarize / Q&A / compare with citations
        ├── Code Intelligence    — Python AST + pattern outlines, code search
        ├── Data Analysis        — pandas inspection + grouped aggregation
        ├── System & Development — git status/log/diff, env info (allowlisted)
        ├── File Management      — preview → approval → execute (single files)
        └── Workspace Automation — duplicates / large files / empty folders / stats

Shared Local MCP Server (:8002) — 29 tools, all workspace-guarded
Backend services: FastAPI (:8001) + Celery worker + Redis + PostgreSQL/pgvector
Indexing: discover → extract (PDF/TXT/MD/code/CSV/XLSX) → chunk → Gemini embeddings → pgvector
Sync: hash-based skip, hash-based move detection, stale deletes, per-file commits
```

Root → Local Coordinator is a double LLM hop (Root → Coordinator → specialist). Future sources (GitHub, Drive, Email, Web) will be peers of Local Coordinator under Root.

## Project Layout

```
app/
  core/        config, database (SQLAlchemy + pgvector), celery
  api/routes/  health, workspace (files/data/code), system, search, indexing, tasks
  services/    workspace, files, extract, chunk, embeddings, indexing,
               search, code, documents, data_analysis, system, file_ops,
               workspace_analysis
  models/      document (Document/DocumentChunk), job (IndexingJob)
  schemas/     workspace, indexing, search
  tasks/       jobs (Celery: ping, index_workspace)
  mcp/         server (FastMCP, 29 tools)
omnifind/
  agent.py               Root Agent
  agents/                7 specialists + local_coordinator
workspace/               Single authorized workspace (mounted rw, guarded by Workspace.resolve)
tests/                   24 test files, 123 tests
```

## Quick Start

```bash
# env
cp .env.example .env   # set GOOGLE_API_KEY, MCP_SERVER_URL, etc.

# run
docker compose up -d --build
curl http://localhost:8001/health          # {status: ok, pgvector: 0.8.x}
curl http://localhost:8000/list-apps       # ["omnifind"]
# ADK Web
open http://localhost:8000

# index the workspace
curl -X POST http://localhost:8001/indexing/start
curl http://localhost:8001/indexing/jobs/1

# search
curl "http://localhost:8001/search?q=machine%20learning&mode=hybrid"

# tests (host)
.venv/bin/pytest tests/ -q
# tests (container)
docker compose exec -T api python -m pytest /app/tests -q
```

## Key Design Decisions

- **Workspace guard:** `Workspace.resolve()` canonicalizes and rejects any path escaping the single authorized root; symlinks outside are skipped. Mount is writable but every file op is preview-token-gated.
- **Preview-token approval:** create/edit/move/copy/delete are two-phase: `confirm=false` → preview + `preview_token` (SHA-256 of exact params incl. content hashes) → `confirm=true` with token. Tampered params → `PREVIEW_MISMATCH`.
- **Code extraction:** Python uses AST (class/function segments, parent nesting, line ranges); other languages use declaration regex; broken Python falls back to line segments. Outlines expose symbols + lines for code-agent citations.
- **Data analysis:** pandas does all math; LLM only interprets. Errors list available columns/sheets instead of guessing.
- **System agent:** allowlist only (`python_version`, `pip_list`, `pytest_collect` + git/env reads), `shell=False`, 30s timeout, 20k output cap. Global `safe.directory *` needed for container/host UID mismatch.
- **Indexing:** streaming SHA-256, per-file commits, failed-file isolation, incremental sync with move detection by hash reuse (no re-embedding), empty `__init__.py` handled.
- **Search:** FTS (GIN) + pgvector cosine + RRF hybrid, all scoped to `indexing_status='indexed'`.

## Services & Ports

| Service | Port | Purpose |
|---------|------|---------|
| agent (ADK Web) | 8000 | Chat + delegation traces |
| api (FastAPI) | 8001 | REST API + OpenAPI |
| mcp | 8002 | MCP streamable-HTTP |
| db (pgvector/pg16) | 5434→5432 | Metadata + embeddings |
| redis | 6379 | Celery broker + result backend |
| worker | — | Celery indexing jobs |

## Testing

- Unit: path traversal, discovery filters, extraction/chunking, hash, outline, data stats, system allowlist, file-ops token binding, sync planner, search RRF, workspace analysis, hierarchy
- Live: API CRUD + search modes, MCP protocol, ADK delegation traces, indexing idempotency, duplicate/move/delete sync
- Current: **123 passed** (host + container), Pyrefly **0 errors**
