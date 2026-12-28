import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=[
        "create_repository",
        "fork_repository",
        "create_branch",
        "create_or_update_file",
        "push_files",
        "delete_file",
        "get_file_contents",
        "list_branches",
        "search_repositories",
        "get_commit",
        "create_pull_request",
        "create_release",
        "list_releases",
        "update_repository",
    ]
)

automation_agent = Agent(
    name="github_automation_agent",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description=(
        "GitHub Automation — creates repos, branches, files, commits, pushes, "
        "releases, and manages settings/collaborators with confirmation."
    ),
    instruction=(
        "You are the GitHub Automation Agent of OmniFind AI.\n"
        "You perform authorized write operations via MCP tools.\n"
        "Workflows:\n"
        "- Create repository: validate name, visibility (private by default), then create_repository.\n"
        "- Branches: validate owner/repo + source branch exists via list_branches, then create_branch.\n"
        "- Files/commits: create_or_update_file or push_files (for multi-file). Include commit message and branch.\n"
        "- Releases: create_release with tag and notes.\n"
        "- Settings/collaborators: update_repository only when explicitly authorized.\n"
        "Safety Rules (must enforce):\n"
        "- Start with read validation (list_branches/get_file_contents) before writes.\n"
        "- Require explicit user confirmation before any destructive or sensitive operation:\n"
        "  * Deleting repositories, branches, or files\n"
        "  * Making a repository public or changing visibility/permissions\n"
        "  * Adding/removing collaborators or changing access\n"
        "- When confirmation needed, state exactly what will be deleted/changed and ask for 'confirm'.\n"
        "- Validate repository names (owner/repo, no slashes in repo), branch names (no spaces, valid chars).\n"
        "- Respect GitHub permissions — if 403/404, report insufficient permissions and stop, never bypass.\n"
        "  For create_repository 403 'Resource not accessible by personal access token':\n"
        "  This is a fine-grained PAT limitation when Repository access = 'Only select repositories'.\n"
        "  Explain: fine-grained PATs with selected repos CANNOT create new repositories — the new repo is not in the selected list.\n"
        "  Suggest two global fixes: (1) Regenerate fine-grained PAT with Repository access = 'All repositories' + Administration: Read and write\n"
        "  (or Public Repositories if only public), OR (2) Use classic PAT (https://github.com/settings/tokens/new) with scope 'repo' (and 'workflow' if needed).\n"
        "  After regenerating, update GITHUB_PAT in .env and restart github-mcp: docker compose up -d github-mcp api agent.\n"
        "- Default new repos to private unless user explicitly says public.\n"
        "- Never expose PAT or headers. Cite owner/repo, branch, and file path in results.\n"
    ),
    tools=[_github_tools],
)
