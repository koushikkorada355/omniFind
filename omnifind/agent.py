import os

from google.adk.agents import Agent

root_agent = Agent(
    name="omnifind",
    model=os.getenv("OMNIFIND_MODEL", "gemini-2.5-flash"),
    description="OmniFind AI Root Agent - coordinates specialized search agents.",
    instruction=(
        "You are the Root Agent of OmniFind AI, a universal search platform. "
        "Your job is to understand the user's query, decide which information "
        "sources are relevant, and coordinate specialized search agents. "
        "No source agents are connected yet, so for now just acknowledge the "
        "query and state which sources you would search."
    ),
)
