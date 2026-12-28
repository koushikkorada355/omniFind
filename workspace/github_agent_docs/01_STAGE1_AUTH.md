# Stage 1 — Authentication & MCP Connectivity (DONE)

Inspector:
- app/core/config.py: github_pat, github_repos, github_mcp_url, github_has_pat, github_repo_list
- app/integrations/github.py: github_status() redacted, github_headers(), validate_github_config()
- app/integrations/github_mcp.py: get_github_mcp_toolset() + check_github_connection()
- .env.example: GITHUB_PAT docs
- docker-compose.yml: github-mcp service (ghcr.io/github/github-mcp-server, least privilege, no volumes)
- app/api/routes/github.py: GET /integrations/github/status (redacted)

Test evidence: 134 passed (host), 14 GitHub/hierarchy tests.

Verification:
  .venv/bin/pytest tests/test_github_config.py tests/test_github_mcp.py tests/test_github_status_endpoint.py -v
  curl http://localhost:8001/integrations/github/status  → {configured, has_pat, pat_preview: ghp_...7890, reachable, tool_count}
