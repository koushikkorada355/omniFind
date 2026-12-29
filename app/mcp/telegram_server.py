"""Telegram MCP Server — dedicated personal-account server.

Exposes Telegram operations as structured MCP tools, grouped logically.
Runs on port 8084 (streamable-http). Independent of LLM reasoning.

Tool groups:
  A. Chat management (5 tools)
  B. Message operations (5 tools)
  C. Contact management (3 tools)
  D. Files and media (4 tools)
  E. Messaging operations (5 tools, preview-gated)
  F. Account management (4 tools)

Total: 26 tools.
"""

from mcp.server.fastmcp import FastMCP

from app.services import telegram_service as svc

mcp = FastMCP("omnifind-telegram", host="0.0.0.0", port=8084)


def _error(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


# ── A. Chat management ──

@mcp.tool()
async def telegram_list_chats(limit: int = 20, offset: int = 0) -> dict:
    """List Telegram conversations (dialogs) with pagination. Returns chats with last message."""
    return await svc.list_conversations(limit=limit, offset=offset)


@mcp.tool()
async def telegram_search_chats(query: str, limit: int = 20) -> dict:
    """Search Telegram conversations by name/username. Use for 'Find my conversation with John'."""
    return await svc.search_conversations_by_name(query=query, limit=limit)


@mcp.tool()
async def telegram_get_chat(chat_id: str) -> dict:
    """Retrieve details for a specific chat by ID or username."""
    return await svc.get_chat_details(chat_id=chat_id)


@mcp.tool()
async def telegram_get_group_members(chat_id: str, limit: int = 50) -> dict:
    """Retrieve group member information where supported (groups/channels). May fail for private chats."""
    return await svc.get_group_members(chat_id=chat_id, limit=limit)


@mcp.tool()
async def telegram_get_history(chat_id: str, limit: int = 20, offset_id: int = 0) -> dict:
    """Retrieve conversation history for a chat with pagination (offset_id)."""
    return await svc.get_conversation_history(chat_id=chat_id, limit=limit, offset_id=offset_id)


# ── B. Message operations ──

@mcp.tool()
async def telegram_search_messages(query: str, chat_id: str | None = None, limit: int = 20) -> dict:
    """Search messages using keywords. Optional chat_id to scope to a conversation."""
    return await svc.search_messages(query=query, chat_id=chat_id, limit=limit)


@mcp.tool()
async def telegram_get_message(chat_id: str, message_id: int) -> dict:
    """Retrieve a particular message by chat_id and message_id."""
    return await svc.get_message(chat_id=chat_id, message_id=message_id)


@mcp.tool()
async def telegram_get_recent_messages(chat_id: str, limit: int = 20) -> dict:
    """Retrieve recent messages from a chat."""
    return await svc.get_recent_messages(chat_id=chat_id, limit=limit)


@mcp.tool()
async def telegram_get_context(chat_id: str, message_id: int, before: int = 5, after: int = 5) -> dict:
    """Retrieve surrounding message context (before/after) for a message."""
    return await svc.get_surrounding_context(chat_id=chat_id, message_id=message_id, before=before, after=after)


@mcp.tool()
async def telegram_search_by_date(chat_id: str | None = None, start_date: str | None = None, end_date: str | None = None, limit: int = 20) -> dict:
    """Search messages using date filters. Dates must be ISO 8601 (e.g. 2025-01-15T00:00:00Z)."""
    return await svc.search_messages_by_date(chat_id=chat_id, start_date=start_date, end_date=end_date, limit=limit)


# ── C. Contact management ──

@mcp.tool()
async def telegram_list_contacts(limit: int = 50) -> dict:
    """List Telegram contacts."""
    return await svc.list_contacts(limit=limit)


@mcp.tool()
async def telegram_search_contacts(query: str, limit: int = 20) -> dict:
    """Search contacts by name/username."""
    return await svc.search_contacts(query=query, limit=limit)


@mcp.tool()
async def telegram_get_contact(contact_id: str) -> dict:
    """Retrieve contact information by ID/username."""
    return await svc.get_contact_info(contact_id=contact_id)


# ── D. Files and media ──

@mcp.tool()
async def telegram_search_documents(chat_id: str | None = None, limit: int = 20) -> dict:
    """Search shared documents (PDFs, files) — e.g. 'Find the PDF shared in my chats'."""
    return await svc.search_shared_documents(chat_id=chat_id, limit=limit)


@mcp.tool()
async def telegram_search_media(chat_id: str | None = None, limit: int = 20) -> dict:
    """Search shared media (photos, videos)."""
    return await svc.search_shared_media(chat_id=chat_id, limit=limit)


@mcp.tool()
async def telegram_get_media_metadata(chat_id: str, message_id: int) -> dict:
    """Retrieve media metadata for a message (no download)."""
    return await svc.get_media_metadata(chat_id=chat_id, message_id=message_id)


@mcp.tool()
async def telegram_download_media(chat_id: str, message_id: int, confirm: bool = False, preview_token: str | None = None) -> dict:
    """Download authorized documents and media. Preview first (confirm=false), then execute with preview_token."""
    return await svc.download_media(chat_id=chat_id, message_id=message_id, confirm=confirm, preview_token=preview_token)


# ── E. Messaging operations (all preview-gated) ──

@mcp.tool()
async def telegram_send_message(chat_id: str, text: str, confirm: bool = False, preview_token: str | None = None) -> dict:
    """Send a text message. Two-phase: preview (confirm=false) returns preview_token, execution requires confirm=true + token."""
    return await svc.send_text_message(chat_id=chat_id, text=text, confirm=confirm, preview_token=preview_token)


@mcp.tool()
async def telegram_reply_to_message(chat_id: str, message_id: int, text: str, confirm: bool = False, preview_token: str | None = None) -> dict:
    """Reply to a specific message. Preview-gated."""
    return await svc.reply_to_message(chat_id=chat_id, message_id=message_id, text=text, confirm=confirm, preview_token=preview_token)


@mcp.tool()
async def telegram_edit_message(chat_id: str, message_id: int, new_text: str, confirm: bool = False, preview_token: str | None = None) -> dict:
    """Edit an eligible message (your own recent message). Preview-gated."""
    return await svc.edit_message(chat_id=chat_id, message_id=message_id, new_text=new_text, confirm=confirm, preview_token=preview_token)


@mcp.tool()
async def telegram_delete_messages(chat_id: str, message_ids: list[int], confirm: bool = False, preview_token: str | None = None) -> dict:
    """Delete eligible messages. Preview-gated. Provide message_ids as list."""
    return await svc.delete_messages(chat_id=chat_id, message_ids=message_ids, confirm=confirm, preview_token=preview_token)


@mcp.tool()
async def telegram_forward_messages(from_chat_id: str, to_chat_id: str, message_ids: list[int], confirm: bool = False, preview_token: str | None = None) -> dict:
    """Forward messages from one chat to another. Preview-gated."""
    return await svc.forward_messages(from_chat_id=from_chat_id, to_chat_id=to_chat_id, message_ids=message_ids, confirm=confirm, preview_token=preview_token)


# ── F. Account management ──

@mcp.tool()
async def telegram_get_account_info() -> dict:
    """Retrieve account information for the authorized Telegram account."""
    return await svc.get_account_info()


@mcp.tool()
async def telegram_check_connection() -> dict:
    """Check connection status and authorization."""
    return await svc.check_connection_status()


@mcp.tool()
async def telegram_reconnect() -> dict:
    """Manage connection recovery — reconnect with backoff."""
    return await svc.manage_connection_recovery()


@mcp.tool()
async def telegram_get_counts() -> dict:
    """Retrieve conversation counts (total, unread, groups)."""
    return await svc.get_conversation_counts()


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
