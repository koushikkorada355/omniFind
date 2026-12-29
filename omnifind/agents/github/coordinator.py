from omnifind.model import get_model
import os

from google.adk.agents import Agent

from omnifind.agents.github.automation import automation_agent
from omnifind.agents.github.code_search import code_search_agent
from omnifind.agents.github.commit import commit_agent
from omnifind.agents.github.issue_pr import issue_pr_agent
from omnifind.agents.github.repository import repository_agent

github_coordinator = Agent(
    name="github_coordinator",
    model=get_model(),
    description="GitHub Coordinator.",
    instruction="You are GitHub Coordinator. LLM delegate to github_repository_agent, github_code_search_agent, github_issue_pr_agent, github_commit_agent, github_automation_agent. Parallel if independent.",
    sub_agents=[
        repository_agent,
        code_search_agent,
        issue_pr_agent,
        commit_agent,
        automation_agent,
    ],
)
