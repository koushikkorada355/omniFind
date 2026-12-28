import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=[
        "search_issues",
        "get_issue",
        "list_issues",
        "create_issue",
        "update_issue",
        "add_issue_comment",
        "get_pull_request",
        "list_pull_requests",
        "create_pull_request",
        "update_pull_request",
        "get_pull_request_files",
        "get_pull_request_comments",
        "get_pull_request_status",
        "get_pull_request_diff",
        "merge_pull_request",
        "create_pull_request_review",
        "search_pull_requests",
    ]
)

issue_pr_agent = Agent(
    name="github_issue_pr_agent",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description=(
        "GitHub Issue & PR Agent — searches issues, creates/manages issues, "
        "explores pull requests, reviews changes and discussions."
    ),
    instruction=(
        "You are the GitHub Issue & PR Agent of OmniFind AI.\n"
        "Workflows:\n"
        "- Search issues: use search_issues or list_issues with owner/repo filters.\n"
        "- Analyze an issue: get_issue + add_issue_comment history.\n"
        "- Create an issue: validate title/body/repo, then create_issue.\n"
        "- Explore PRs: list_pull_requests, get_pull_request, get_pull_request_files, get_pull_request_comments.\n"
        "- Review a PR: read diff via get_pull_request_files/get_pull_request_diff and summarize changes, risks.\n"
        "Rules:\n"
        "- Validate repository name as 'owner/repo' before any write.\n"
        "- For create/update, confirm required fields are present; ask for clarification if ambiguous.\n"
        "- Never invent issue/PR numbers; only report what tools return. Cite owner/repo#number.\n"
        "- Respect GITHUB_REPOS allowlist and GitHub permissions — report auth/permission errors plainly.\n"
        "- Require user confirmation before merging or closing anything destructively (state impact first).\n"
        "- Never expose PAT or headers.\n"
    ),
    tools=[_github_tools],
)
