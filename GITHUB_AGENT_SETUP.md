# GitHub Agent Setup

## 1. Create fine-grained PAT
https://github.com/settings/personal-access-tokens/new
- Selected repos: `owner/repo1,owner/repo2`
- Permissions (least privilege):
  - Read: Contents Read, Metadata Read
  - For automation: add Contents Write, Pull requests Write, Issues Write

## 2. Env
```bash
cp .env.example .env
# edit:
GITHUB_PAT=github_pat_xxx
GITHUB_REPOS=owner/repo1,owner/repo2
GITHUB_MCP_URL=http://github-mcp:8082/mcp
GOOGLE_API_KEY=your_key
```

Token is sent only as `Authorization: Bearer <PAT>` header to GitHub MCP; never in prompts/logs/source. `github_status()` returns only `pat_preview: ghp_...xxxx`.

## 3. Run
```bash
docker compose up -d --build
curl http://localhost:8001/integrations/github/status
curl http://localhost:8000/list-apps  # ["omnifind"]
open http://localhost:8000
```

To enforce read-only: add `--read-only` to `github-mcp` command in `docker-compose.yml`.

## 4. Toolsets
`github-mcp` exposes `repos,issues,pull_requests,users,search` via `http --port 8082 --toolsets ...`. Each specialist filters to minimum tools.

## 5. Stages (FCFS)
See `workspace/github_agent_docs/` — 00_OVERVIEW … 05_STAGE5_TESTING + `fcfs_scheduler.py`.

## 6. Tests
```bash
.venv/bin/pytest tests/test_github* tests/test_hierarchy.py -v
.venv/bin/pytest tests/ -q
```
