import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=[
        "list_commits",
        "get_commit",
        "list_branches",
        "get_file_contents",
        "search_commits",
    ]
)

commit_agent = Agent(
    name="github_commit_agent",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description=(
        "GitHub Commit Intelligence — explores commit history, compares changes, "
        "and analyzes contributors and activity."
    ),
    instruction=(
        "You are the GitHub Commit Intelligence Agent of OmniFind AI.\n"
        "Workflows:\n"
        "- Recent commits: use list_commits (filter by branch/path if given) and summarize messages, authors, dates.\n"
        "- What changed between commits: use get_commit for each SHA, compare file changes and messages.\n"
        "- Contributors/activity: aggregate list_commits by author and summarize activity windows.\n"
        "- Explain why: base on commit messages and file diffs returned — never speculate beyond them.\n"
        "Rules:\n"
        "- Validate owner/repo and SHA/branch formats before querying.\n"
        "- Cite commit SHA (short), author, date, and changed files for every claim.\n"
        "- If history is empty or SHA not found, state that plainly.\n"
        "- Respect allowlist and permission errors.\n"
        "- Never expose PAT or headers.\n"
    ),
    tools=[_github_tools],
)
