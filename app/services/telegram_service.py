"""Telegram service — business logic for all MCP tools.

All methods are async and delegate to Telethon via telegram_client.get_client().
They return plain dicts safe for MCP JSON (no session bytes, no api_hash, no phone).

Write / destructive ops use preview-token approval (mirrors file_ops pattern).
"""

import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import settings

log = logging.getLogger(__name__)

PREVIEW_TOKEN_CHARS = 16


def _preview_token(operation: dict) -> str:
    canonical = json.dumps(operation, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:PREVIEW_TOKEN_CHARS]


def _check_token(operation: dict, preview_token: str | None) -> None:
    if not preview_token:
        raise ValueError(
            "This operation requires confirmation. Preview first (confirm=false) "
            "then repeat with confirm=true and the returned preview_token."
        )
    expected = _preview_token(operation)
    # constant time compare
    if len(preview_token) != len(expected):
        raise ValueError("preview_token does not match — preview again before executing.")
    mismatch = 0
    for a, b in zip(preview_token, expected):
        mismatch |= ord(a) ^ ord(b)
    if mismatch != 0:
        raise ValueError("preview_token does not match — preview again before executing.")


def _preview(operation: dict, summary: str) -> dict:
    return {
        "preview": True,
        "requires_confirmation": True,
        "summary": summary,
        "operation": operation,
        "preview_token": _preview_token(operation),
    }


def _error(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def _safe_chat(chat: Any) -> dict:
    try:
        return {
            "id": getattr(chat, "id", None),
            "title": getattr(chat, "title", None) or getattr(chat, "first_name", None) or str(getattr(chat, "id", "")),
            "username": getattr(chat, "username", None),
            "type": type(chat).__name__,
            "participants_count": getattr(chat, "participants_count", None),
            "is_group": getattr(chat, "megagroup", False) or getattr(chat, "gigagroup", False) or False,
            "is_channel": getattr(chat, "broadcast", False) or False,
        }
    except Exception:
        return {"id": None, "title": "unknown"}


def _safe_message(msg: Any) -> dict:
    try:
        media_info = None
        if getattr(msg, "media", None) is not None:
            media = msg.media
            # Don't expose file path, just metadata
            media_info = {
                "has_media": True,
                "media_type": type(media).__name__,
                "document": None,
            }
            doc = getattr(media, "document", None)
            if doc is not None:
                attrs = getattr(doc, "attributes", [])
                fname = None
                for a in attrs:
                    if hasattr(a, "file_name"):
                        fname = a.file_name
                        break
                media_info["document"] = {
                    "id": getattr(doc, "id", None),
                    "mime_type": getattr(doc, "mime_type", None),
                    "size": getattr(doc, "size", None),
                    "file_name": fname,
                    "date": getattr(doc, "date", None).isoformat() if getattr(doc, "date", None) else None,
                }
            photo = getattr(media, "photo", None)
            if photo is not None:
                media_info["photo_id"] = getattr(photo, "id", None)
        text = getattr(msg, "text", None) or getattr(msg, "message", None) or ""
        return {
            "id": getattr(msg, "id", None),
            "chat_id": getattr(msg, "chat_id", None) or getattr(getattr(msg, "peer_id", None), "channel_id", None) or getattr(getattr(msg, "peer_id", None), "user_id", None),
            "text": text,
            "date": getattr(msg, "date", None).isoformat() if getattr(msg, "date", None) else None,
            "from_id": getattr(getattr(msg, "from_id", None), "user_id", None) if getattr(msg, "from_id", None) else None,
            "reply_to_msg_id": getattr(getattr(msg, "reply_to", None), "reply_to_msg_id", None) if getattr(msg, "reply_to", None) else None,
            "media": media_info,
        }
    except Exception as exc:
        return {"id": getattr(msg, "id", None), "text": "", "error": str(exc)[:200]}


def _safe_contact(contact: Any) -> dict:
    try:
        user = getattr(contact, "user", contact)  # Contact vs User
        return {
            "id": getattr(user, "id", None) or getattr(contact, "user_id", None),
            "first_name": getattr(user, "first_name", None),
            "last_name": getattr(user, "last_name", None),
            "username": getattr(user, "username", None),
            "phone": "***",  # never expose
            "is_contact": getattr(user, "contact", None),
            "is_bot": getattr(user, "bot", False),
        }
    except Exception:
        return {"id": None, "username": None}


async def _get_client():
    from app.integrations.telegram_client import get_client

    return await get_client()


async def _require_authorized(client) -> dict | None:
    """Return error dict if not authorized, else None. Used before any data operation."""
    try:
        if not await client.is_user_authorized():
            return _error("NOT_AUTHORIZED", "Telegram not authorized — complete POST /integrations/telegram/auth/start then /auth/complete (Swagger) before using Telegram tools")
    except Exception as exc:
        return _error("NOT_AUTHORIZED", f"Telegram authorization check failed: {str(exc)[:300]}")
    return None


# ── A. Chat management ──

async def list_conversations(limit: int = 20, offset: int = 0) -> dict:
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        dialogs = await client.get_dialogs(limit=limit, offset_date=None, offset_id=0, offset_peer=None)
        # paginate manually via offset
        dialogs = dialogs[offset : offset + limit] if offset else dialogs[:limit]
        chats = [_safe_chat(d.entity) for d in dialogs]
        for c, d in zip(chats, dialogs):
            c["unread_count"] = getattr(d, "unread_count", 0)
            c["last_message"] = _safe_message(d.message) if getattr(d, "message", None) else None
        return {"count": len(chats), "chats": chats, "offset": offset, "limit": limit}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def search_conversations_by_name(query: str, limit: int = 20) -> dict:
    if not query or not query.strip():
        return _error("INVALID_QUERY", "query must be non-empty")
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        dialogs = await client.get_dialogs(limit=100)
        q = query.lower()
        matched = []
        for d in dialogs:
            entity = d.entity
            title = (getattr(entity, "title", None) or getattr(entity, "first_name", None) or "") + " " + (getattr(entity, "username", None) or "")
            if q in title.lower():
                c = _safe_chat(entity)
                c["unread_count"] = getattr(d, "unread_count", 0)
                matched.append(c)
            if len(matched) >= limit:
                break
        if not matched:
            return {"count": 0, "chats": [], "message": f"No conversations matching '{query}'"}
        return {"count": len(matched), "chats": matched}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def get_chat_details(chat_id: str) -> dict:
    if not chat_id or str(chat_id).strip() in ("", "None"):
        return _error("INVALID_CHAT", "chat_id must be a valid Telegram chat ID or username — search via telegram_search_chats first")
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        entity = await resolve_entity(client, chat_id)
        info = _safe_chat(entity)
        # Try to get full chat
        try:
            full = await client.get_entity(entity)
            info["participants_count"] = getattr(full, "participants_count", info.get("participants_count"))
        except Exception:
            pass
        return info
    except ValueError as exc:
        return _error("NOT_FOUND", str(exc))
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def get_group_members(chat_id: str, limit: int = 50) -> dict:
    if not chat_id or str(chat_id).strip() in ("", "None"):
        return _error("INVALID_CHAT", "chat_id required")
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        entity = await resolve_entity(client, chat_id)
        # Check if group/channel
        participants = await client.get_participants(entity, limit=limit)
        members = []
        for p in participants:
            members.append({
                "id": getattr(p, "id", None),
                "username": getattr(p, "username", None),
                "first_name": getattr(p, "first_name", None),
                "last_name": getattr(p, "last_name", None),
                "is_bot": getattr(p, "bot", False),
            })
        return {"chat_id": chat_id, "count": len(members), "members": members, "limit": limit}
    except Exception as exc:
        msg = str(exc)
        if "not a group" in msg.lower() or "ChatAdminRequired" in msg:
            return _error("NOT_SUPPORTED", f"Group members not available for this chat: {msg[:300]}")
        return _error("TELEGRAM_ERROR", msg[:500])


async def get_conversation_history(chat_id: str, limit: int = 20, offset_id: int = 0) -> dict:
    if not chat_id or str(chat_id).strip() in ("", "None"):
        return _error("INVALID_CHAT", "chat_id required — search chats first to get a valid ID")
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity, with_rate_limit

        entity = await resolve_entity(client, chat_id)
        messages = await with_rate_limit(client.get_messages(entity, limit=limit, offset_id=offset_id))
        # Telethon returns list or single; normalize
        if not isinstance(messages, list):
            messages = [messages] if messages else []
        msgs = [_safe_message(m) for m in messages if m is not None]
        return {"chat_id": chat_id, "count": len(msgs), "messages": msgs, "limit": limit, "offset_id": offset_id}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


# ── B. Message operations ──

async def search_messages(query: str, chat_id: str | None = None, limit: int = 20) -> dict:
    if not query or not query.strip():
        return _error("INVALID_QUERY", "query must be non-empty")
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity, with_rate_limit

        entity = None
        if chat_id:
            if str(chat_id).strip() in ("", "None"):
                return _error("INVALID_CHAT", "chat_id is invalid (None) — search chats first")
            entity = await resolve_entity(client, chat_id)
        # Use Telethon search: get_messages with search filter
        messages = await with_rate_limit(client.get_messages(entity, limit=limit, search=query))
        if not isinstance(messages, list):
            messages = [messages] if messages else []
        msgs = [_safe_message(m) for m in messages if m]
        if not msgs:
            return {"count": 0, "messages": [], "message": f"No messages matching '{query}'" + (f" in chat {chat_id}" if chat_id else "")}
        return {"query": query, "chat_id": chat_id, "count": len(msgs), "messages": msgs}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def get_message(chat_id: str, message_id: int) -> dict:
    if not chat_id or str(chat_id).strip() in ("", "None"):
        return _error("INVALID_CHAT", "chat_id required")
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        entity = await resolve_entity(client, chat_id)
        msg = await client.get_messages(entity, ids=message_id)
        if msg is None:
            return _error("NOT_FOUND", f"Message {message_id} not found in chat {chat_id}")
        # get_messages with ids returns Message or list
        if isinstance(msg, list):
            msg = msg[0] if msg else None
        if msg is None:
            return _error("NOT_FOUND", f"Message {message_id} not found")
        return _safe_message(msg)
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def get_recent_messages(chat_id: str, limit: int = 20) -> dict:
    return await get_conversation_history(chat_id, limit=limit, offset_id=0)


async def get_surrounding_context(chat_id: str, message_id: int, before: int = 5, after: int = 5) -> dict:
    if not chat_id or str(chat_id).strip() in ("", "None"):
        return _error("INVALID_CHAT", "chat_id required")
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        entity = await resolve_entity(client, chat_id)
        # Fetch messages around the target: Telethon doesn't have direct surrounding, so fetch offset
        # Use offset_id = message_id + after +1, limit = before+after+1, then filter
        # Simpler: get messages with offset_id = message_id + after +1? Actually offset_id is exclusive.
        # Let's fetch with ids around? Use get_messages with offset
        # Fetch before messages (older): offset_id=message_id, limit=before
        # Fetch after messages (newer): need to use min_id? Use iterative search
        target = await client.get_messages(entity, ids=message_id)
        if target is None or (isinstance(target, list) and not target[0]):
            return _error("NOT_FOUND", f"Message {message_id} not found")
        if isinstance(target, list):
            target = target[0]
        before_msgs = await client.get_messages(entity, limit=before, offset_id=message_id, reverse=False)
        after_msgs = await client.get_messages(entity, limit=after, min_id=message_id)
        # after_msgs with min_id returns newer messages (> message_id)
        if not isinstance(before_msgs, list):
            before_msgs = [before_msgs] if before_msgs else []
        if not isinstance(after_msgs, list):
            after_msgs = [after_msgs] if after_msgs else []
        before_safe = [_safe_message(m) for m in before_msgs if m]
        after_safe = [_safe_message(m) for m in after_msgs if m]
        target_safe = _safe_message(target)
        return {
            "chat_id": chat_id,
            "target": target_safe,
            "before": before_safe,
            "after": after_safe,
            "count_before": len(before_safe),
            "count_after": len(after_safe),
        }
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def search_messages_by_date(chat_id: str | None = None, start_date: str | None = None, end_date: str | None = None, limit: int = 20) -> dict:
    try:
        from datetime import datetime, timezone

        def parse(d: str | None) -> datetime | None:
            if not d:
                return None
            # Accept ISO 8601
            try:
                dt = datetime.fromisoformat(d.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except Exception:
                raise ValueError(f"Invalid date format: {d} — use ISO 8601 (e.g. 2025-01-15T00:00:00Z)")

        start = parse(start_date)
        end = parse(end_date)
        if start and end and start > end:
            return _error("INVALID_DATE", "start_date must be before end_date")

        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        if chat_id and str(chat_id).strip() in ("", "None"):
            return _error("INVALID_CHAT", "chat_id is None")
        entity = await resolve_entity(client, chat_id) if chat_id else None
        # Fetch recent and filter by date (Telethon has offset_date)
        messages = await client.get_messages(entity, limit=limit * 3, offset_date=end if end else None)
        if not isinstance(messages, list):
            messages = [messages] if messages else []
        filtered = []
        for m in messages:
            if m is None or getattr(m, "date", None) is None:
                continue
            d = m.date
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            if start and d < start:
                continue
            if end and d > end:
                continue
            filtered.append(_safe_message(m))
            if len(filtered) >= limit:
                break
        if not filtered:
            return {"count": 0, "messages": [], "message": "No messages in date range"}
        return {"count": len(filtered), "messages": filtered, "start_date": start_date, "end_date": end_date, "chat_id": chat_id}
    except ValueError as exc:
        return _error("INVALID_DATE", str(exc))
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


# ── C. Contact management ──

async def list_contacts(limit: int = 50) -> dict:
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from telethon.tl.functions.contacts import GetContactsRequest

        result = await client(GetContactsRequest(hash=0))
        users = getattr(result, "users", [])
        contacts = [_safe_contact(u) for u in users[:limit]]
        return {"count": len(contacts), "contacts": contacts}
    except Exception as exc:
        # Do not call non-existent get_contacts — surface real error with hint
        msg = str(exc)[:500]
        if "get_contacts" in msg:
            msg = "Contact listing failed via GetContactsRequest. " + msg
        # If not authorized, map to NOT_AUTHORIZED for clearer MCP error
        if "NOT_AUTHORIZED" in msg or "authorized" in msg.lower():
            return _error("NOT_AUTHORIZED", msg)
        return _error("TELEGRAM_ERROR", msg)


async def search_contacts(query: str, limit: int = 20) -> dict:
    if not query or not query.strip():
        return _error("INVALID_QUERY", "query must be non-empty")
    res = await list_contacts(limit=200)
    if "error" in res:
        return res
    q = query.lower()
    matched = []
    for c in res["contacts"]:
        hay = f"{c.get('first_name','')} {c.get('last_name','')} {c.get('username','')}".lower()
        if q in hay:
            matched.append(c)
        if len(matched) >= limit:
            break
    if not matched:
        return {"count": 0, "contacts": [], "message": f"No contacts matching '{query}'"}
    return {"count": len(matched), "contacts": matched}


async def get_contact_info(contact_id: str) -> dict:
    if not contact_id or str(contact_id).strip() in ("", "None"):
        return _error("INVALID_CONTACT", "contact_id required")
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        entity = await resolve_entity(client, contact_id)
        # Get full user
        return {
            "id": getattr(entity, "id", None),
            "first_name": getattr(entity, "first_name", None),
            "last_name": getattr(entity, "last_name", None),
            "username": getattr(entity, "username", None),
            "phone": "***",
            "is_bot": getattr(entity, "bot", False),
            "is_contact": getattr(entity, "contact", False),
            "verified": getattr(entity, "verified", False),
            "status": str(getattr(entity, "status", None)) if getattr(entity, "status", None) else None,
        }
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


# ── D. Files and media ──

async def _search_media(chat_id: str | None, filter_type: str, limit: int = 20) -> dict:
    # Normalize chat_id: treat "None" string as None (global search)
    if isinstance(chat_id, str) and chat_id.strip() in ("", "None", "null"):
        chat_id = None
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity
        from telethon.tl.types import InputMessagesFilterDocument, InputMessagesFilterPhotos, InputMessagesFilterPhotoVideo, InputMessagesFilterVideo

        filter_map = {
            "document": InputMessagesFilterDocument(),
            "media": InputMessagesFilterPhotoVideo(),
            "photo": InputMessagesFilterPhotos(),
            "video": InputMessagesFilterVideo(),
        }
        mf = filter_map.get(filter_type, InputMessagesFilterDocument())
        entity = None
        if chat_id:
            entity = await resolve_entity(client, chat_id)
        msgs = await client.get_messages(entity, limit=limit, filter=mf)
        if not isinstance(msgs, list):
            msgs = [msgs] if msgs else []
        results = []
        for m in msgs:
            if m is None:
                continue
            sm = _safe_message(m)
            results.append(sm)
        return {"filter": filter_type, "chat_id": chat_id, "count": len(results), "messages": results}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def search_shared_documents(chat_id: str | None = None, limit: int = 20) -> dict:
    return await _search_media(chat_id, "document", limit)


async def search_shared_media(chat_id: str | None = None, limit: int = 20) -> dict:
    return await _search_media(chat_id, "media", limit)


async def get_media_metadata(chat_id: str, message_id: int) -> dict:
    msg = await get_message(chat_id, message_id)
    if "error" in msg:
        return msg
    media = msg.get("media")
    if not media or not media.get("has_media"):
        return _error("NO_MEDIA", f"Message {message_id} has no media")
    return {"chat_id": chat_id, "message_id": message_id, "media": media}


async def download_media(chat_id: str, message_id: int, confirm: bool = False, preview_token: str | None = None) -> dict:
    operation = {"op": "download_media", "chat_id": str(chat_id), "message_id": int(message_id)}
    if not confirm:
        msg = await get_media_metadata(chat_id, message_id)
        if "error" in msg:
            return msg
        doc = msg.get("media", {}).get("document") or {}
        fname = doc.get("file_name") or f"media_{message_id}"
        size = doc.get("size") or 0
        max_bytes = settings.telegram_max_file_size_mb * 1024 * 1024
        if size and size > max_bytes:
            return _error("FILE_TOO_LARGE", f"File {size} bytes exceeds limit {max_bytes} bytes ({settings.telegram_max_file_size_mb} MB)")
        return _preview(operation, f"Download '{fname}' ({size} bytes) from message {message_id} in chat {chat_id}")

    try:
        _check_token(operation, preview_token)
    except ValueError as exc:
        return _error("PREVIEW_MISMATCH", str(exc))

    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        entity = await resolve_entity(client, chat_id)
        msg = await client.get_messages(entity, ids=message_id)
        if msg is None or (isinstance(msg, list) and not msg[0]):
            return _error("NOT_FOUND", f"Message {message_id} not found")
        if isinstance(msg, list):
            msg = msg[0]
        if not getattr(msg, "media", None):
            return _error("NO_MEDIA", "No media in message")

        # Check size again
        media = msg.media
        doc = getattr(media, "document", None)
        if doc and getattr(doc, "size", 0) > settings.telegram_max_file_size_mb * 1024 * 1024:
            return _error("FILE_TOO_LARGE", f"File exceeds {settings.telegram_max_file_size_mb} MB limit")

        download_dir = Path(settings.telegram_download_dir)
        download_dir.mkdir(parents=True, exist_ok=True)
        # Use Telethon download
        path = await client.download_media(msg, file=str(download_dir))
        if not path:
            return _error("DOWNLOAD_FAILED", "Failed to download media")
        # Ensure path is inside download_dir (prevent traversal)
        p = Path(path).resolve()
        if not str(p).startswith(str(download_dir.resolve())):
            return _error("DOWNLOAD_FAILED", "Downloaded path outside allowed directory")
        return {"downloaded": True, "path": str(p), "chat_id": chat_id, "message_id": message_id, "size_bytes": p.stat().st_size if p.exists() else None}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


# ── E. Messaging operations (preview-token guarded) ──

async def send_text_message(chat_id: str, text: str, confirm: bool = False, preview_token: str | None = None) -> dict:
    if not text or not text.strip():
        return _error("INVALID_MESSAGE", "text must be non-empty")
    if len(text) > 4096:
        return _error("MESSAGE_TOO_LONG", "Telegram max message length is 4096 characters")
    operation = {"op": "send_message", "chat_id": str(chat_id), "text_sha": hashlib.sha256(text.encode()).hexdigest(), "text_len": len(text)}
    if not confirm:
        return _preview(operation, f"Send message ({len(text)} chars) to chat {chat_id}: \"{text[:80]}{'...' if len(text)>80 else ''}\"")

    try:
        _check_token(operation, preview_token)
    except ValueError as exc:
        return _error("PREVIEW_MISMATCH", str(exc))

    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity, with_rate_limit

        entity = await resolve_entity(client, chat_id)
        sent = await with_rate_limit(client.send_message(entity, text))
        return {"sent": True, "chat_id": chat_id, "message_id": getattr(sent, "id", None), "text": text[:200]}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def reply_to_message(chat_id: str, message_id: int, text: str, confirm: bool = False, preview_token: str | None = None) -> dict:
    if not text or not text.strip():
        return _error("INVALID_MESSAGE", "text must be non-empty")
    operation = {"op": "reply", "chat_id": str(chat_id), "message_id": int(message_id), "text_sha": hashlib.sha256(text.encode()).hexdigest()}
    if not confirm:
        return _preview(operation, f"Reply to message {message_id} in chat {chat_id}: \"{text[:80]}\"")

    try:
        _check_token(operation, preview_token)
    except ValueError as exc:
        return _error("PREVIEW_MISMATCH", str(exc))

    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity, with_rate_limit

        entity = await resolve_entity(client, chat_id)
        sent = await with_rate_limit(client.send_message(entity, text, reply_to=message_id))
        return {"sent": True, "chat_id": chat_id, "reply_to": message_id, "message_id": getattr(sent, "id", None)}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def edit_message(chat_id: str, message_id: int, new_text: str, confirm: bool = False, preview_token: str | None = None) -> dict:
    if not new_text or not new_text.strip():
        return _error("INVALID_MESSAGE", "new_text must be non-empty")
    operation = {"op": "edit", "chat_id": str(chat_id), "message_id": int(message_id), "text_sha": hashlib.sha256(new_text.encode()).hexdigest()}
    if not confirm:
        return _preview(operation, f"Edit message {message_id} in chat {chat_id}")

    try:
        _check_token(operation, preview_token)
    except ValueError as exc:
        return _error("PREVIEW_MISMATCH", str(exc))

    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        entity = await resolve_entity(client, chat_id)
        # Telethon edit
        await client.edit_message(entity, message_id, new_text)
        return {"edited": True, "chat_id": chat_id, "message_id": message_id}
    except Exception as exc:
        msg = str(exc)
        if "not modified" in msg.lower() or "MessageNotModified" in msg:
            return _error("NOT_MODIFIED", "Message not modified — new text identical or edit window expired")
        if "not allowed" in msg.lower() or "MessageAuthorRequired" in msg:
            return _error("NOT_ALLOWED", "Cannot edit this message — only your own recent messages are editable")
        return _error("TELEGRAM_ERROR", msg[:500])


async def delete_messages(chat_id: str, message_ids: list[int], confirm: bool = False, preview_token: str | None = None) -> dict:
    if not message_ids:
        return _error("INVALID_MESSAGE", "message_ids must be non-empty list")
    # Canonicalize for token
    sorted_ids = sorted(int(x) for x in message_ids)
    operation = {"op": "delete", "chat_id": str(chat_id), "ids": sorted_ids}
    if not confirm:
        return _preview(operation, f"Delete {len(sorted_ids)} message(s) {sorted_ids} in chat {chat_id}")

    try:
        _check_token(operation, preview_token)
    except ValueError as exc:
        return _error("PREVIEW_MISMATCH", str(exc))

    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity

        entity = await resolve_entity(client, chat_id)
        await client.delete_messages(entity, sorted_ids)
        return {"deleted": True, "chat_id": chat_id, "message_ids": sorted_ids}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def forward_messages(from_chat_id: str, to_chat_id: str, message_ids: list[int], confirm: bool = False, preview_token: str | None = None) -> dict:
    if not message_ids:
        return _error("INVALID_MESSAGE", "message_ids must be non-empty")
    sorted_ids = sorted(int(x) for x in message_ids)
    operation = {"op": "forward", "from_chat_id": str(from_chat_id), "to_chat_id": str(to_chat_id), "ids": sorted_ids}
    if not confirm:
        return _preview(operation, f"Forward {len(sorted_ids)} message(s) from {from_chat_id} to {to_chat_id}")

    try:
        _check_token(operation, preview_token)
    except ValueError as exc:
        return _error("PREVIEW_MISMATCH", str(exc))

    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        from app.integrations.telegram_client import resolve_entity, with_rate_limit

        from_entity = await resolve_entity(client, from_chat_id)
        to_entity = await resolve_entity(client, to_chat_id)
        # Fetch messages to forward
        msgs = await client.get_messages(from_entity, ids=sorted_ids)
        if not isinstance(msgs, list):
            msgs = [msgs] if msgs else []
        msgs = [m for m in msgs if m is not None]
        if not msgs:
            return _error("NOT_FOUND", "No messages found to forward")
        forwarded = await with_rate_limit(client.forward_messages(to_entity, msgs, from_entity))
        # forwarded may be list
        fwd_ids = []
        if isinstance(forwarded, list):
            fwd_ids = [getattr(m, "id", None) for m in forwarded]
        else:
            fwd_ids = [getattr(forwarded, "id", None)]
        return {"forwarded": True, "from_chat_id": from_chat_id, "to_chat_id": to_chat_id, "forwarded_ids": fwd_ids}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


# ── F. Account management ──

async def get_account_info() -> dict:
    try:
        client = await _get_client()
        me = await client.get_me()
        if me is None:
            return _error("NOT_AUTHORIZED", "Not authorized — complete Telegram auth first")
        return {
            "id": getattr(me, "id", None),
            "username": getattr(me, "username", None),
            "first_name": getattr(me, "first_name", None),
            "last_name": getattr(me, "last_name", None),
            "phone": "***",
            "is_bot": getattr(me, "bot", False),
            "verified": getattr(me, "verified", False),
        }
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])


async def check_connection_status() -> dict:
    try:
        from app.integrations.telegram_session import has_persisted_session, session_fingerprint
        from app.core.config import settings

        client = await _get_client()
        is_connected = client.is_connected()
        authorized = False
        try:
            authorized = await client.is_user_authorized()
        except Exception:
            pass
        return {
            "connected": bool(is_connected),
            "authorized": authorized,
            "configured": settings.telegram_has_credentials,
            "has_session": has_persisted_session(),
            "session_fingerprint": session_fingerprint(),
        }
    except Exception as exc:
        return {"connected": False, "authorized": False, "error": str(exc)[:500]}


async def manage_connection_recovery() -> dict:
    try:
        from app.integrations.telegram_client import reconnect_with_backoff

        client = await reconnect_with_backoff()
        is_connected = client.is_connected()
        authorized = await client.is_user_authorized()
        return {"reconnected": bool(is_connected), "authorized": authorized, "connected": bool(is_connected)}
    except Exception as exc:
        return _error("RECONNECT_FAILED", str(exc)[:500])


async def get_conversation_counts() -> dict:
    try:
        client = await _get_client()
        auth_err = await _require_authorized(client)
        if auth_err:
            return auth_err
        dialogs = await client.get_dialogs(limit=1000)
        total = len(dialogs)
        unread = sum(getattr(d, "unread_count", 0) for d in dialogs)
        groups = sum(1 for d in dialogs if getattr(d.entity, "megagroup", False) or getattr(d.entity, "broadcast", False))
        contacts = sum(1 for d in dialogs if getattr(d.entity, "contact", False))
        return {"total_conversations": total, "unread_total": unread, "group_channel_count": groups, "contact_count": contacts}
    except Exception as exc:
        return _error("TELEGRAM_ERROR", str(exc)[:500])
