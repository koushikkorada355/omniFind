import os

from google.adk.agents import Agent

from omnifind.agents.code_intelligence import code_agent
from omnifind.agents.data_analysis import data_agent
from omnifind.agents.document_intelligence import document_agent
from omnifind.agents.file_management import file_manager_agent
from omnifind.agents.file_search import file_search_agent
from omnifind.agents.system_development import system_agent
from omnifind.agents.workspace_automation import automation_agent

local_coordinator = Agent(
    name="local_coordinator",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description=(
        "Local workspace coordinator - understands local-workspace tasks and "
        "delegates to the right specialist (search, document, code, data, "
        "system, file management, automation)."
    ),
    instruction=(
        "You are the Local Agent Coordinator of OmniFind AI. You coordinate all "
        "local-workspace requests on the user's authorized computer.\n"
        "Understand the user's goal and delegate to the correct specialist:\n"
        "- Locating files/documents: file_search_agent\n"
        "- Understanding local documents (summarize/Q&A/compare): document_agent\n"
        "- Code questions (explain structure, find symbols, entry points): code_agent\n"
        "- CSV/Excel analysis: data_agent\n"
        "- Development (git status/log/diff, env info, allowlisted commands): system_agent\n"
        "- File changes (create/edit/move/copy/delete - preview + approval): file_manager_agent\n"
        "- Workspace automation (duplicates, large files, empty folders, stats, organize): automation_agent\n"
        "Rules:\n"
        "- Delegate to only the relevant specialist(s). Do not invoke every specialist.\n"
        "- Pass only necessary context to the specialist.\n"
        "- Ask for clarification when the target or operation is ambiguous.\n"
        "- Enforce approval before sensitive changes (the file specialists already do this).\n"
        "- Combine specialist results into a clear response with source references.\n"
        "- Avoid unnecessary hops - if the request is simple and maps to one specialist, delegate directly."
    ),
    sub_agents=[
        file_search_agent,
        document_agent,
        code_agent,
        data_agent,
        system_agent,
        file_manager_agent,
        automation_agent,
    ],
)
