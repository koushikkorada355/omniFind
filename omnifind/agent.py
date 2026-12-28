import os

from google.adk.agents import Agent

from omnifind.agents.drive.coordinator import drive_coordinator
from omnifind.agents.github.coordinator import github_coordinator
from omnifind.agents.local_coordinator import local_coordinator

root_agent = Agent(
    name="omnifind",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description="OmniFind AI Root Agent - coordinates all knowledge sources.",
    instruction=(
        "You are the Root Agent of OmniFind AI, a universal search and knowledge "
        "discovery platform. Understand the user's query and delegate to the right "
        "domain agent.\n"
        "- Any local-workspace request (search, document understanding, code, data "
        "analysis, git/dev, file changes, workspace automation): delegate to "
        "local_coordinator, which will route to the correct local specialist.\n"
        "- Any GitHub request (repos, code search, issues/PRs, commits, automation): "
        "delegate to github_coordinator, which will route to its specialist.\n"
        "- Any Google Drive request (search Drive, document Q&A, manage files, sync/activity): "
        "delegate to drive_coordinator, which will route to its specialist.\n"
        "- For greetings or general questions, answer directly without delegation.\n"
        "- Present specialist findings with their source references (local: file path, "
        "page/section; GitHub: owner/repo, file, commit, issue#; Drive: file name + drive_id/section).\n"
        "- Never invent results. If a specialist reports no matches or an "
        "unavailable source, state that limitation clearly."
    ),
    sub_agents=[local_coordinator, github_coordinator, drive_coordinator],
)
