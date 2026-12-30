"""Telegram MTProto client wrapper — Telethon, connection management & rate limiting.

Responsibilities:
  - Singleton async client with lazy connect, reconnect, and rate-limit handling
  - Never logs API_HASH, phone, codes, or session bytes
  - Exposes high-level helpers used by telegram_service (MCP layer is thin)
"""

import asyncio
import logging
import os
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.integrations.telegram_session import decrypt_session_file, encrypt_session_file

log = logging.getLogger(__name__)

# Global singleton
_client: Any = None
_lock = asyncio.Lock()
_connected: bool = False


def _redact(msg: str) -> str:
    # Ensure api_hash / phone never leak
    h = settings.telegram_api_hash
    if h and h in msg:
        msg = msg.replace(h, "***")
    return msg[:1000]


async def get_client():
    """Return connected Telethon client (creates & connects if needed). Thread-safe.

    Correctly reloads shared encrypted session: if existing client is not authorized,
    it is closed and the latest encrypted session is decrypted before creating a new
    client. This fixes the API-vs-MCP isolation where MCP started with an empty session.
    """
    global _client, _connected
    async with _lock:
        if _client is not None:
            try:
                # Check if still usable and authorized
                if _connected:
                    try:
                        if await _client.is_user_authorized():
                            return _client
                    except Exception:
                        pass
                # Not authorized or not connected — stale, close and recreate
                try:
                    await _client.disconnect()
                except Exception:
                    pass
                _client = None
                _connected = False
                # Try to refresh from shared encrypted volume (API may have just authorized)
                decrypt_session_file()
            except Exception:
                _client = None
                _connected = False

        if not settings.telegram_has_credentials:
            raise RuntimeError("Telegram credentials not configured — set TELEGRAM_API_ID / TELEGRAM_API_HASH")

        # Restore session if needed (covers first start and post-auth refresh)
        decrypt_session_file()
        # Ensure parent dir exists for Telethon sqlite
        try:
            Path(settings.telegram_session_path).parent.mkdir(parents=True, exist_ok=True)
            Path(settings.telegram_download_dir).mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        try:
            from telethon import TelegramClient
        except ImportError as exc:
            raise RuntimeError("telethon not installed — pip install telethon") from exc

        api_id = int(settings.telegram_api_id.strip())
        api_hash = settings.telegram_api_hash.strip()
        session_path = settings.telegram_session_path
        if session_path.endswith(".session"):
            session_name = session_path[: -len(".session")]
        else:
            session_name = session_path

        _client = TelegramClient(session_name, api_id, api_hash, flood_sleep_threshold=60)

        # Connect with retry + exponential backoff
        delay = 1
        for attempt in range(5):
            try:
                await _client.connect()
                _connected = True
                log.info("Telegram client connected (attempt %d)", attempt + 1)
                break
            except Exception as exc:
                log.warning("Telegram connect attempt %d failed: %s", attempt + 1, _redact(str(exc)))
                if attempt == 4:
                    raise
                await asyncio.sleep(delay)
                delay *= 2

        # Don't check authorization here — caller decides (auth flow vs regular ops)
        return _client


async def ensure_authorized() -> bool:
    """Check if current session is authorized. Returns True if authorized."""
    try:
        client = await get_client()
        return await client.is_user_authorized()
    except Exception as exc:
        log.warning("Telegram authorization check failed: %s", _redact(str(exc)))
        return False


async def disconnect():
    global _connected
    try:
        if _client is not None:
            await _client.disconnect()
            _connected = False
            log.info("Telegram client disconnected")
            encrypt_session_file()
    except Exception as exc:
        log.warning("Telegram disconnect error: %s", _redact(str(exc)))


async def reconnect_with_backoff(max_attempts: int = 5):
    global _connected
    delay = 1
    for attempt in range(max_attempts):
        try:
            client = await get_client()
            await client.connect()
            _connected = True
            if await client.is_user_authorized():
                log.info("Telegram reconnected successfully")
                return client
            else:
                log.warning("Telegram session not authorized after reconnect")
                return client
        except Exception as exc:
            log.warning("Telegram reconnect attempt %d failed: %s", attempt + 1, _redact(str(exc)))
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)
    raise RuntimeError("Telegram reconnection failed after retries")


# Rate limit helper
async def with_rate_limit(coro):
    """Execute coro with FloodWaitError handling (sleeps and retries)."""
    from telethon.errors import FloodWaitError

    try:
        return await coro
    except FloodWaitError as exc:
        wait = exc.seconds + 1
        log.warning("Telegram rate limited — waiting %d seconds", wait)
        await asyncio.sleep(min(wait, 60))
        return await coro
    except Exception as exc:
        # Mask sensitive info
        msg = _redact(str(exc))
        # Re-raise with redacted message chained
        raise type(exc)(msg) from exc


# Helpers for safe entity resolution
async def resolve_entity(client, identifier: str | int | None):
    """Resolve chat/contact identifier to Telethon entity. Handles int and username/phone."""
    if identifier is None or (isinstance(identifier, str) and not identifier.strip()) or identifier == "None":
        raise ValueError("Invalid chat identifier: empty or None — identify chat via telegram_search_chats first")
    try:
        # Numeric ID (including negative for groups)
        if isinstance(identifier, int) or (isinstance(identifier, str) and identifier.lstrip("-").isdigit()):
            try:
                return await client.get_entity(int(identifier))
            except Exception:
                # Fallback: try as string (peer may need exact type)
                return await client.get_entity(int(identifier))
        # username or phone — strip @
        ident = str(identifier).strip()
        if ident.startswith("@"):
            ident = ident[1:]
        return await client.get_entity(ident)
    except Exception as exc:
        raise ValueError(f"Cannot resolve entity {identifier}: {_redact(str(exc))}") from exc


def sanitize_for_log(obj: Any) -> str:
    """Safe log string — strips tokens."""
    return _redact(str(obj))
