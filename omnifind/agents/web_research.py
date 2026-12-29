"""Web Research Agent — LLM-powered web search via Tavily.

Simple, no coordinator layer: Root delegates directly to this agent.
The agent uses a single FunctionTool `tavily_search` that wraps the Tavily
API (app.integrations.tavily). LLM reasoning handles query formulation,
result analysis, and citation generation.
"""

from omnifind.model import get_model

from google.adk.agents import Agent
from google.adk.tools import FunctionTool

from app.integrations.tavily import search_web


def tavily_search(
    query: str,
    max_results: int = 5,
    search_depth: str = "basic",
    include_answer: bool = False,
) -> dict:
    """Search the web via Tavily and return citation-ready results.

    Args:
        query: Search query (non-empty string).
        max_results: Number of results to return (1-10, default 5).
        search_depth: 'basic' (fast) or 'advanced' (more thorough, slower).
        include_answer: If true, Tavily returns a generated answer snippet.

    Returns:
        Dict with 'query', 'count', 'results' (each has title, url, content, score)
        or {'error': {'code': ..., 'message': ...}} on failure.
    """
    return search_web(
        query=query,
        max_results=max_results,
        search_depth=search_depth,
        include_answer=include_answer,
    )


# Single FunctionTool — keeps architecture simple, one LLM hop after Root
_web_search_tool = FunctionTool(tavily_search)

web_research_agent = Agent(
    name="web_research_agent",
    model=get_model(),
    description="Web research — searches the web via Tavily, analyzes results, answers with citations.",
    instruction=(
        "You are Web Research Agent. You understand research requests, perform web searches using tavily_search, "
        "analyze the retrieved information, and generate useful answers with proper source citations.\n"
        "Workflow:\n"
        "1. Understand the user's research question and formulate 1-2 concise search queries if needed.\n"
        "2. Call tavily_search (use max_results 5-10, search_depth basic for speed or advanced for depth).\n"
        "3. If results are insufficient, try a refined query.\n"
        "4. Synthesize an answer from the results — be concise, factual, and helpful. Do not hallucinate beyond sources.\n"
        "5. Cite sources inline with [Title](URL) or numbered citations [1], [2] and list Sources at end with title + URL.\n"
        "6. If search returns an error (NOT_CONFIGURED, RATE_LIMITED, TIMEOUT), explain gracefully and suggest next steps.\n"
        "7. If no results found, say so and suggest rephrasing.\n"
        "Always cite every factual claim with its source URL."
    ),
    tools=[_web_search_tool],
)
