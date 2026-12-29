from omnifind.model import get_model
import os

from google.adk.agents import Agent

from omnifind.agents.drive.coordinator import drive_coordinator
from omnifind.agents.github.coordinator import github_coordinator
from omnifind.agents.local_coordinator import local_coordinator
from omnifind.agents.telegram.agent import telegram_agent
from omnifind.agents.web_research import web_research_agent

root_agent = Agent(
    name="omnifind",
    model=get_model(),
    description="OmniFind AI Root Agent - coordinates all knowledge sources.",
    instruction=(
        "You are Root. Delegate local→local_coordinator, GitHub→github_coordinator, "
        "Drive→drive_coordinator, web research→web_research_agent, Telegram→telegram_agent. "
        " LLM only. Cite sources. For Telegram: delegate any Telegram/personal chat/message/contact/media request to telegram_agent."
    ),
    sub_agents=[local_coordinator, github_coordinator, drive_coordinator, web_research_agent, telegram_agent],
)
