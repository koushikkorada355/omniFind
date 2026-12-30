from omnifind.model import get_model
import os

from google.adk.agents import Agent

from omnifind.agents.drive.activity import drive_activity_agent
from omnifind.agents.drive.document_intelligence import drive_document_agent
from omnifind.agents.drive.management import drive_management_agent
from omnifind.agents.drive.search import drive_search_agent

drive_coordinator = Agent(
    name="drive_coordinator",
    model=get_model(),
    description="Drive Coordinator.",
    instruction="You are Drive Coordinator. LLM delegate to drive_search_agent, drive_document_agent, drive_management_agent, drive_activity_agent. For 'list my files' delegate once to drive_search_agent and return its actual file names/IDs — do not delegate in a loop and do not claim unauthorized unless the specialist's tool call itself returned 401 in this turn.",
    sub_agents=[
        drive_search_agent,
        drive_document_agent,
        drive_management_agent,
        drive_activity_agent,
    ],
)
