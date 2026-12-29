from omnifind.model import get_model
import os

from google.adk.agents import Agent

from omnifind.agents.drive.coordinator import drive_coordinator
from omnifind.agents.github.coordinator import github_coordinator
from omnifind.agents.local_coordinator import local_coordinator

root_agent = Agent(
    name="omnifind",
    model=get_model(),
    description="OmniFind AI Root Agent - coordinates all knowledge sources.",
    instruction="You are Root. Delegate local→local_coordinator, GitHub→github_coordinator, Drive→drive_coordinator. LLM only. Cite sources.",
    sub_agents=[local_coordinator, github_coordinator, drive_coordinator],
)
