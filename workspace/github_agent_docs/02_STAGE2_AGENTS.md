# Stage 2 — GitHub Specialist Agents (DONE)

Location: omnifind/agents/github/

- repository.py: github_repository_agent — search_repositories, get_file_contents, list_branches, list_commits, get_commit
- code_search.py: github_code_search_agent — search_code, search_repositories, get_file_contents
- issue_pr.py: github_issue_pr_agent — search_issues, get_issue/list_issues, create/update_issue, PR suite
- commit.py: github_commit_agent — list_commits, get_commit, list_branches, get_file_contents
- automation.py: github_automation_agent — create_repository, create_branch, create_or_update_file/push_files, releases, settings
- coordinator.py: github_coordinator — LLM delegates, parallel when independent, no deterministic router
- __init__.py: exports

Each agent:
  model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite")
  tools=[get_github_mcp_toolset(tool_filter=[...])]  # least privilege
  instruction enforces: cite owner/repo/path/SHA, never expose PAT, respect allowlist.

All 5 + coordinator verified via test_hierarchy.py.
