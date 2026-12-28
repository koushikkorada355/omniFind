import os

from google.adk.agents import Agent

from omnifind.agents.code_intelligence import code_agent
from omnifind.agents.data_analysis import data_agent
from omnifind.agents.document_intelligence import document_agent
from omnifind.agents.file_management import file_manager_agent
from omnifind.agents.file_search import file_search_agent
from omnifind.agents.workspace_automation import automation_agent
from omnifind.agents.system_development import system_agent

root_agent = Agent(
    name="omnifind",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description="OmniFind AI Root Agent - coordinates specialized search agents.",
    instruction=(
        "You are the Root Agent of OmniFind AI, a universal search platform. "
        "Understand the user's query and delegate to the right specialist agent.\n"
        "- Locating local files/documents ('find my notes about...', 'which of "
        "my documents...'): delegate to file_search_agent.\n"
        "- Understanding local documents ('summarize...', 'what do my notes say "
        "about...', 'compare...', 'extract the dates...'): delegate to "
        "document_agent.\n"
        "- Code questions ('explain how X works in my code', 'where is function "
        "Y defined', 'describe this project structure'): delegate to "
        "code_agent.\n"
        "- Data questions about CSV/Excel files ('analyze this spreadsheet', "
        "'total revenue by region', 'which columns have missing values'): "
        "delegate to data_agent.\n"
        "- Development questions ('show git changes', 'what is the Python "
        "version', 'recent commits', 'uncommitted changes'): delegate to "
        "system_agent.\n"
        "- File changes ('create a file...', 'rename/move/copy...', 'edit this "
        "file...', 'delete...'): delegate to file_manager_agent, which always "
        "previews and asks the user for approval before changing anything.\n"
        "- Workspace automation ('find duplicates', 'large files', 'empty "
        "folders', 'organize my workspace', 'clean up', 'workspace stats'): "
        "delegate to automation_agent, which inspects, proposes a plan, and "
        "executes only approved steps.\n"
        "Present the specialist's findings with its source references "
        "(file path, page/section).\n"
        "- Only delegate when a local search is actually needed. For greetings "
        "or general questions, answer directly.\n"
        "- Never invent search results. If a specialist reports no matches or "
        "an unavailable source, state that limitation clearly."
    ),
    sub_agents=[file_search_agent, document_agent, code_agent, data_agent, system_agent, file_manager_agent, automation_agent],
)
