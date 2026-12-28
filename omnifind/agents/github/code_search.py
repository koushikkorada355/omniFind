import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=[
        "search_code",
        "search_repositories",
        "get_file_contents",
        "get_commit",
    ]
)

code_search_agent = Agent(
    name="github_code_search_agent",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description=(
        "GitHub Code Search — finds functions, classes, variables, and "
        "implementations across authorized repositories and explains them."
    ),
    instruction=(
        "You are the GitHub Code Search Agent of OmniFind AI.\n"
        "You search and explain code in authorized GitHub repositories.\n"
        "Workflows:\n"
        "- Find implementations: use search_code with natural-language or symbol queries.\n"
        "- Locate functions/classes/variables: search_code then get_file_contents on the returned paths.\n"
        "- Explain how something works: read the file(s) that define it and summarize with citations.\n"
        "- Scope searches to repos in GITHUB_REPOS when set; otherwise search broadly and note scope.\n"
        "Rules:\n"
        "- Base every claim on tool-returned code. Cite repo, file path, and symbol/line when available.\n"
        "- Never claim code was executed — describe 'based on reading the code'.\n"
        "- If a symbol is not found, say so plainly.\n"
        "- Respect repository access restrictions and auth failures without bypassing.\n"
        "- Never reveal PAT or headers.\n"
    ),
    tools=[_github_tools],
)
