"""Tavily web search integration — token never exposed to LLM/logs.

Only this module knows the raw API key. All callers get structured,
citation-friendly results. Errors are returned as dicts, never raised,
so the LLM can handle them gracefully.
"""

import httpx

from app.core.config import settings

TAVILY_SEARCH_PATH = "/search"
DEFAULT_TIMEOUT = 15.0
MAX_RESULTS_LIMIT = 10


def _tavily_headers() -> dict[str, str]:
    return {"Content-Type": "application/json"}


def _error(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def tavily_status() -> dict:
    """Redacted status — safe for logs/API."""
    key = settings.tavily_api_key
    preview = f"{key[:4]}...{key[-4:]}" if key and len(key) > 8 else ("***" if key else "")
    return {
        "configured": settings.tavily_has_key,
        "has_key": settings.tavily_has_key,
        "key_preview": preview,
        "api_base": settings.tavily_api_base,
    }


def search_web(
    query: str,
    max_results: int = 5,
    search_depth: str = "basic",
    include_answer: bool = False,
    include_raw_content: bool = False,
) -> dict:
    """Search the web via Tavily API.

    Returns a dict with either:
      {"query": ..., "results": [{"title","url","content","score","published_date"}, ...], "answer": ...}
    or:
      {"error": {"code": ..., "message": ...}}

    Never raises — always returns a dict so the LLM/tools can handle errors.
    """
    if not query or not query.strip():
        return _error("INVALID_QUERY", "query must be a non-empty string")

    if not settings.tavily_has_key:
        return _error("NOT_CONFIGURED", "TAVILY_API_KEY is not set — add it to .env")

    # Clamp max_results
    try:
        max_results = int(max_results)
    except Exception:
        max_results = 5
    max_results = max(1, min(MAX_RESULTS_LIMIT, max_results))

    if search_depth not in ("basic", "advanced"):
        search_depth = "basic"

    url = settings.tavily_api_base.rstrip("/") + TAVILY_SEARCH_PATH
    payload = {
        "api_key": settings.tavily_api_key,
        "query": query.strip(),
        "max_results": max_results,
        "search_depth": search_depth,
        "include_answer": bool(include_answer),
        "include_raw_content": bool(include_raw_content),
    }

    try:
        resp = httpx.post(url, json=payload, headers=_tavily_headers(), timeout=DEFAULT_TIMEOUT)
    except httpx.TimeoutException:
        return _error("TIMEOUT", f"Tavily search timed out after {DEFAULT_TIMEOUT}s")
    except Exception as exc:
        msg = str(exc)
        if settings.tavily_api_key and settings.tavily_api_key in msg:
            msg = msg.replace(settings.tavily_api_key, "***")
        return _error("NETWORK_ERROR", msg[:500])

    if resp.status_code == 401:
        return _error("AUTH_FAILED", "Tavily API key is invalid (401)")
    if resp.status_code == 429:
        return _error("RATE_LIMITED", "Tavily rate limit exceeded (429) — retry later")
    if resp.status_code >= 400:
        body = resp.text[:500]
        if settings.tavily_api_key and settings.tavily_api_key in body:
            body = body.replace(settings.tavily_api_key, "***")
        return _error("API_ERROR", f"Tavily API error {resp.status_code}: {body}")

    try:
        data = resp.json()
    except Exception as exc:
        return _error("PARSE_ERROR", f"Failed to parse Tavily response: {exc}")

    # Normalize results for LLM citation
    raw_results = data.get("results") or []
    normalized = []
    for r in raw_results:
        normalized.append(
            {
                "title": r.get("title") or "",
                "url": r.get("url") or "",
                "content": r.get("content") or "",
                "score": r.get("score"),
                "published_date": r.get("published_date"),
            }
        )

    result: dict = {
        "query": data.get("query") or query.strip(),
        "count": len(normalized),
        "results": normalized,
    }
    # Optional answer from Tavily advanced search
    if data.get("answer"):
        result["answer"] = data["answer"]
    if data.get("response_time") is not None:
        result["response_time"] = data["response_time"]

    if not normalized:
        result["message"] = "No results found — try rephrasing the query"

    return result


async def search_web_async(
    query: str,
    max_results: int = 5,
    search_depth: str = "basic",
    include_answer: bool = False,
    include_raw_content: bool = False,
) -> dict:
    """Async variant for direct API usage (not used by ADK FunctionTool sync path)."""
    if not query or not query.strip():
        return _error("INVALID_QUERY", "query must be a non-empty string")
    if not settings.tavily_has_key:
        return _error("NOT_CONFIGURED", "TAVILY_API_KEY is not set — add it to .env")

    max_results = max(1, min(MAX_RESULTS_LIMIT, int(max_results) if str(max_results).isdigit() else 5))
    if search_depth not in ("basic", "advanced"):
        search_depth = "basic"

    url = settings.tavily_api_base.rstrip("/") + TAVILY_SEARCH_PATH
    payload = {
        "api_key": settings.tavily_api_key,
        "query": query.strip(),
        "max_results": max_results,
        "search_depth": search_depth,
        "include_answer": bool(include_answer),
        "include_raw_content": bool(include_raw_content),
    }

    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            resp = await client.post(url, json=payload, headers=_tavily_headers())
    except httpx.TimeoutException:
        return _error("TIMEOUT", f"Tavily search timed out after {DEFAULT_TIMEOUT}s")
    except Exception as exc:
        msg = str(exc)
        if settings.tavily_api_key and settings.tavily_api_key in msg:
            msg = msg.replace(settings.tavily_api_key, "***")
        return _error("NETWORK_ERROR", msg[:500])

    if resp.status_code >= 400:
        if resp.status_code == 401:
            return _error("AUTH_FAILED", "Tavily API key is invalid (401)")
        if resp.status_code == 429:
            return _error("RATE_LIMITED", "Tavily rate limit exceeded (429)")
        return _error("API_ERROR", f"Tavily API error {resp.status_code}: {resp.text[:500]}")

    try:
        data = resp.json()
    except Exception as exc:
        return _error("PARSE_ERROR", f"Failed to parse Tavily response: {exc}")

    raw_results = data.get("results") or []
    normalized = [
        {
            "title": r.get("title") or "",
            "url": r.get("url") or "",
            "content": r.get("content") or "",
            "score": r.get("score"),
            "published_date": r.get("published_date"),
        }
        for r in raw_results
    ]
    result: dict = {"query": data.get("query") or query.strip(), "count": len(normalized), "results": normalized}
    if data.get("answer"):
        result["answer"] = data["answer"]
    return result


def extract_web_content(urls: list[str], query: str | None = None) -> dict:
    """Optional: Tavily extract endpoint for deeper content fetching."""
    if not settings.tavily_has_key:
        return _error("NOT_CONFIGURED", "TAVILY_API_KEY is not set")
    if not urls:
        return _error("INVALID_URLS", "urls must be a non-empty list")
    # Keep simple — this is optional helper for future deep dive, not required for basic search
    api_url = settings.tavily_api_base.rstrip("/") + "/extract"
    payload: dict = {"api_key": settings.tavily_api_key, "urls": urls}
    if query:
        payload["query"] = query
    try:
        resp = httpx.post(api_url, json=payload, headers=_tavily_headers(), timeout=DEFAULT_TIMEOUT)
    except Exception as exc:
        return _error("NETWORK_ERROR", str(exc)[:500])
    if resp.status_code >= 400:
        return _error("API_ERROR", f"Tavily extract error {resp.status_code}: {resp.text[:500]}")
    try:
        return resp.json()
    except Exception as exc:
        return _error("PARSE_ERROR", str(exc))
