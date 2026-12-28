# Stage 5 — Testing & Example Requests (VERIFY)

Run:
  .venv/bin/pytest tests/ -q                      # expect 139+ passed
  .venv/bin/pytest tests/test_github* tests/test_hierarchy.py -v

Examples the agent supports (via ADK Web http://localhost:8000):
  - Find repositories related to FastAPI.
  - Explain architecture of owner/repo (reads README + get_file_contents /)
  - Find where authentication is implemented. (search_code "authentication")
  - Search for function `def authenticate` across repos.
  - Summarize recent commits (list_commits, get_commit)
  - Analyze pull request owner/repo#42 (get_pull_request + files + comments)
  - Create GitHub issue in owner/repo
  - Create private repository OmniFind-Backend (create_repository)
  - Create branch feature/x and commit changes (create_branch + push_files)
  - Explain differences between abc123..def456 (get_commit diffs)

Docs: See GITHUB_AGENT_SETUP.md at repo root for full setup.

Add GITHUB_PAT to .env then:
  docker compose up -d --build
  curl http://localhost:8001/integrations/github/status
  open http://localhost:8000  # chat with omnifind
