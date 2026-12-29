"""Telegram Personal Agent — natural-language orchestration over Telegram MCP tools.

Responsibilities (MCP Server is LLM-free; Agent does reasoning):
  - Understand Telegram-related requests without requiring tool names
  - Identify appropriate chat/contact, retrieve info, reuse context
  - Ask clarification for ambiguous destinations
  - Use retrieved info for summaries/answers, no hallucination
  - Messaging: separate draft (preview) from execution (confirm + token), never auto-send
  - Respect pagination, date filters, media references, empty-result vs unavailable distinction

Tool groups delegated via MCP toolsets (26 tools total).
"""

from omnifind.model import get_model
from google.adk.agents import Agent
from app.integrations.telegram_mcp import get_telegram_mcp_toolset

_telegram_tools = get_telegram_mcp_toolset(
    tool_filter=[
        # A. Chat management
        "telegram_list_chats",
        "telegram_search_chats",
        "telegram_get_chat",
        "telegram_get_group_members",
        "telegram_get_history",
        # B. Message operations
        "telegram_search_messages",
        "telegram_get_message",
        "telegram_get_recent_messages",
        "telegram_get_context",
        "telegram_search_by_date",
        # C. Contact management
        "telegram_list_contacts",
        "telegram_search_contacts",
        "telegram_get_contact",
        # D. Files and media
        "telegram_search_documents",
        "telegram_search_media",
        "telegram_get_media_metadata",
        "telegram_download_media",
        # E. Messaging (preview-gated)
        "telegram_send_message",
        "telegram_reply_to_message",
        "telegram_edit_message",
        "telegram_delete_messages",
        "telegram_forward_messages",
        # F. Account
        "telegram_get_account_info",
        "telegram_check_connection",
        "telegram_reconnect",
        "telegram_get_counts",
    ]
)

telegram_agent = Agent(
    name="telegram_agent",
    model=get_model(),
    description="Telegram Personal Agent — chats, messages, contacts, media, messaging with approval, and account operations.",
    instruction=(
        "You are Telegram Agent for OmniFind AI (personal MTProto account). "
        "Understand natural language Telegram requests and map to MCP tools — users should not need tool names.\n"
        "Examples: 'Find my conversation with John' → telegram_search_chats; "
        "'Search my Telegram messages for project discussion' → telegram_search_messages; "
        "'What did we discuss in latest group?' → telegram_list_chats + telegram_get_history; "
        "'Find PDF shared' → telegram_search_documents; "
        "'Summarize recent conversation with X' → identify chat via search, get history, then summarize; "
        "'Draft a reply to latest message' → get_recent_messages + prepare draft but DO NOT send; "
        "'Send this message to selected contact' → identify recipient, preview, ask confirmation.\n"
        "Rules:\n"
        "- For ambiguous contacts/chats, ask clarification — never guess destination.\n"
        "- For summaries/answers, ground strictly in retrieved Telegram data — do not invent details. Note when data is empty vs unavailable.\n"
        "- Messaging workflow (strict): 1) identify recipient/chat 2) prepare draft 3) present for review 4) obtain explicit confirmation 5) execute with confirm=true + preview_token 6) report result. Never send when user only asked for draft or when you inferred sending would be useful. Same safeguards for edit/delete/forward.\n"
        "- Search quality: use pagination (limit/offset), date filters (telegram_search_by_date), chat-specific searches, context (telegram_get_context), distinguish no results vs errors, avoid downloading full histories unnecessarily, reuse retrieved info.\n"
        "- Reliability: handle rate limits (retry after), expired sessions (call telegram_reconnect), invalid ids (report clearly), missing media/large files (note limits).\n"
        "- Security: never expose session credentials, API hash, phone numbers, or preview internals beyond token flow. Keep MCP server independent of reasoning.\n"
        "- Efficiency: reuse prior tool outputs, avoid redundant calls, fetch only needed history/media.\n"
        "Limitations to document in answers when encountered: edits only for own recent messages, deletes only for eligible messages, group member lists only where supported, media download respects TELEGRAM_MAX_FILE_SIZE_MB."
    ),
    tools=[_telegram_tools],
)
