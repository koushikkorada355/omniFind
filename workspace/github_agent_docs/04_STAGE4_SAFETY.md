# Stage 4 — Safety & Permissions (DONE)

Principle: start read, enable writes via PAT scopes.

Helpers: app/integrations/github.py — validate_repo_name(), validate_branch_name(), is_destructive_operation()
  - repo: owner/repo regex ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$
  - branch: ^[A-Za-z0-9/_\-.]+$ plus no leading/trailing slash, no spaces

Automation agent instruction enforces:
  - Read validation before writes (list_branches/get_file_contents)
  - Explicit confirmation before: delete repo/branch/file, make public, change visibility, collaborator changes
  - Default new repos to private unless user says public
  - Validate names before calling tools
  - Report 403/permission errors, never bypass

docker-compose.yml: github-mcp command now
  http --port 8082 --toolsets repos,issues,pull_requests,users,search --log-level info
  (remove --read-only to allow writes; add --read-only to enforce read-only)
  Env: GITHUB_PERSONAL_ACCESS_TOKEN from GITHUB_PAT

.env.example updated with write scopes guidance and read-only flag note.
