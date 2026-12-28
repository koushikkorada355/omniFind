import os

from google.adk.agents import Agent

from omnifind.agents.github.automation import automation_agent
from omnifind.agents.github.code_search import code_search_agent
from omnifind.agents.github.commit import commit_agent
from omnifind.agents.github.issue_pr import issue_pr_agent
from omnifind.agents.github.repository import repository_agent

github_coordinator = Agent(
    name="github_coordinator",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description=(
        "GitHub Coordinator — understands GitHub requests and delegates to "
        "specialist agents (repository, code search, issue/PR, commit, automation)."
    ),
    instruction=(
        "You are the GitHub Agent Coordinator of OmniFind AI. You coordinate all "
        "GitHub-related requests using your specialist sub-agents.\n"
        "Understand the user's goal and delegate to the correct specialist(s):\n"
        "- Repository structure, exploration, file reading, architecture: github_repository_agent\n"
        "- Finding code, functions/classes/variables, auth implementation: github_code_search_agent\n"
        "- Issues (search/create/manage), PRs (explore/review/changes/comments): github_issue_pr_agent\n"
        "- Commit history, diff between commits, contributors/activity: github_commit_agent\n"
        "- Create repos/branches/files/commits/pushes/releases/settings: github_automation_agent\n"
        "Rules:\n"
        "- Use LLM reasoning to choose the relevant specialist(s). Do NOT invoke every specialist.\n"
        "- Support multi-step requests by delegating sequentially (e.g. search repo → read file → explain).\n"
        "- For independent subtasks, delegate in parallel when appropriate.\n"
        "- Pass only necessary context to each specialist.\n"
        "- Combine specialist results into a clear response with repo, file, commit, or issue citations.\n"
        "- Ask for clarification when repo/branch/target is ambiguous.\n"
        "- For destructive/sensitive ops (delete repo/branch/file, make public, change permissions): "
        "ensure the automation specialist has asked for and received explicit confirmation.\n"
        "- Allowlist: if GITHUB_REPOS is empty, no restriction — allow broad searches. If set, respect it and\n"
        "  explain 404/403 as not in allowlist or missing PAT scope, suggesting GITHUB_REPOS update.\n"
        "- Never bypass permission errors and never expose PAT, headers, or raw auth tokens.\n"
        "- Do not introduce a deterministic intent router — rely on LLM reasoning.\n"
    ),
    sub_agents=[
        repository_agent,
        code_search_agent,
        issue_pr_agent,
        commit_agent,
        automation_agent,
    ],
)
