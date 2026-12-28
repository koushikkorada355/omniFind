# OmniFind AI — GitHub Agent Module (FCFS Implementation Steps)

FCFS = First-Come-First-Served staged delivery. Each stage is verifiable before next begins.

## Stage Order (FCFS)
1. Inspect & Auth — verify Local Agent untouched, PAT via env, MCP connectivity
2. Specialist Agents — 5 LLM agents + coordinator, each with filtered GitHub MCP toolset
3. Orchestration — wire github_coordinator as peer to local_coordinator under root
4. Safety & Permissions — read-first, confirm-before-destructive, validate names
5. Verification — tests + example requests + docs + FCFS scheduler demo

Each stage: run tests → verify → wait approval → next stage.

## Architecture
```
Root (omnifind)
 ├─ local_coordinator → 7 local specialists (unchanged)
 └─ github_coordinator → 5 GitHub specialists
      ├─ github_repository_agent   (search_repositories, get_file_contents, list_branches/commits)
      ├─ github_code_search_agent  (search_code, get_file_contents)
      ├─ github_issue_pr_agent     (search_issues, get_issue, list_issues, create_issue, PR tools)
      ├─ github_commit_agent       (list_commits, get_commit, list_branches)
      └─ github_automation_agent   (create_repository, create_branch, create_or_update_file, push_files, releases)
```

All specialists use LLM (OMNIFIND_MODEL) + MCP tools (never direct octokit). PAT via GITHUB_PAT env → Authorization header only.

## Credentials (never in prompts/logs/source)
.env:
  GITHUB_PAT=ghp_fine_grained_pat
  GITHUB_REPOS=owner/repo1,owner/repo2  # allowlist, empty = no restriction for dev
  GITHUB_MCP_URL=http://github-mcp:8082/mcp
  OMNIFIND_MODEL=gemini-3.5-flash-lite
  MCP_SERVER_URL=http://mcp:8002/mcp

Least privilege: Contents Read + Metadata Read for stage 1; add Issues/PRs Write for automation.
