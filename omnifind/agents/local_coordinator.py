from omnifind.model import get_model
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
    model=get_model(),
    description="Local workspace coordinator.",
    instruction="You are Local Coordinator. Delegate to 1 specialist via LLM. Do not call all.",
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
