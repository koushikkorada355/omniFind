import os

from google.adk.agents import Agent

from omnifind.agents.drive.activity import drive_activity_agent
from omnifind.agents.drive.document_intelligence import drive_document_agent
from omnifind.agents.drive.management import drive_management_agent
from omnifind.agents.drive.search import drive_search_agent

drive_coordinator = Agent(
    name="drive_coordinator",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description="Drive Coordinator — routes Drive requests to search/intelligence/management/activity specialists.",
    instruction=(
        "You are the Google Drive Coordinator of OmniFind AI.\n"
        "You coordinate all Drive-related requests.\n"
        "Delegation:\n"
        "- Search files/folders/content: drive_search_agent\n"
        "- Summarize/analyze/Q&A about documents: drive_document_agent\n"
        "- Create/update/move/delete/organize files: drive_management_agent\n"
        "- Changes, indexing status, sync activity: drive_activity_agent\n"
        "Rules:\n"
        "- Use LLM reasoning to choose specialist(s); do not invoke all.\n"
        "- Support multi-step (search → read → summarize) sequentially; independent tasks in parallel.\n"
        "- Require confirmation before destructive operations (delete, permission changes).\n"
        "- Never bypass OAuth or per-user isolation.\n"
        "- Never expose OAuth tokens.\n"
        "- Do not use a deterministic router — LLM reasoning only.\n"
    ),
    sub_agents=[
        drive_search_agent,
        drive_document_agent,
        drive_management_agent,
        drive_activity_agent,
    ],
)
