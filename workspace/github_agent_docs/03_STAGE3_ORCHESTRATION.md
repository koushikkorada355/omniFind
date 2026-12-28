# Stage 3 — Orchestration (DONE)

omnifind/agent.py:
  root_agent sub_agents=[local_coordinator, github_coordinator]
  - Root instruction: GitHub requests → github_coordinator, local → local_coordinator, greetings → direct.
  - Both coordinators are LLM hops (Root → Coordinator → specialist) — matches Local double-hop pattern.

github_coordinator instruction:
  - LLM chooses specialist(s), not every specialist per request.
  - Multi-step via sequential delegation, independent subtasks in parallel.
  - No deterministic intent router — LLM reasoning only.

Verification:
  .venv/bin/pytest tests/test_hierarchy.py -v  → 5 passed including github coordinator checks.

Example routing:
  "Find repos related to FastAPI" → github_repository_agent (search_repositories)
  "Where is auth implemented?" → github_code_search_agent (search_code + get_file_contents)
  "Summarize recent commits" → github_commit_agent
  "Analyze PR #12" → github_issue_pr_agent
  "Create private repo OmniFind-Backend" → github_automation_agent
