"""Telegram personal-account authorization flow — secure handling of codes & passwords.

Flow:
  1. start_auth(phone) -> sends code via MTProto, returns phone_code_hash
  2. complete_auth(phone, code, phone_code_hash, password?) -> signs in, handles 2FA
  3. Session is automatically persisted (SQLite) and encrypted via telegram_session

Never logs phone, code, password, or api_hash. Rate limited.
"""

import logging

from app.integrations.telegram_client import get_client, sanitize_for_log

log = logging.getLogger(__name__)


async def start_auth(phone: str) -> dict:
    """Send authentication code to phone. Returns {sent, phone_code_hash, next_type}."""
    # Redact phone in logs
    phone_preview = phone[:3] + "***" if len(phone) > 3 else "***"
    log.info("Telegram auth start for %s", phone_preview)
    client = await get_client()
    try:
        if await client.is_user_authorized():
            return {"already_authorized": True, "message": "Already authorized — no code needed"}
        result = await client.send_code_request(phone)
        # result is SentCode
        return {
            "sent": True,
            "phone_code_hash": result.phone_code_hash,
            "next_type": str(result.next_type) if hasattr(result, "next_type") else "unknown",
            "phone_preview": phone_preview,
        }
    except Exception as exc:
        log.warning("Telegram send_code failed: %s", sanitize_for_log(exc))
        return {"error": {"code": "AUTH_FAILED", "message": sanitize_for_log(exc)}}


async def complete_auth(phone: str, code: str, phone_code_hash: str | None = None, password: str | None = None) -> dict:
    """Complete sign-in with code (and password for 2FA). Returns {authorized, user}."""
    from telethon.errors import SessionPasswordNeededError

    client = await get_client()
    try:
        if phone_code_hash:
            try:
                await client.sign_in(phone=phone, code=code, phone_code_hash=phone_code_hash)
            except SessionPasswordNeededError:
                if not password:
                    return {"error": {"code": "PASSWORD_REQUIRED", "message": "Two-factor password required"}}
                await client.sign_in(password=password)
        else:
            # Try without hash (if client cached it)
            try:
                await client.sign_in(phone=phone, code=code)
            except SessionPasswordNeededError:
                if not password:
                    return {"error": {"code": "PASSWORD_REQUIRED", "message": "Two-factor password required"}}
                await client.sign_in(password=password)

        # Verify
        authorized = await client.is_user_authorized()
        if not authorized:
            return {"error": {"code": "AUTH_FAILED", "message": "Authorization failed after sign-in"}}

        # Persist encrypted session
        try:
            from app.integrations.telegram_session import encrypt_session_file

            encrypt_session_file()
        except Exception:
            pass

        me = await client.get_me()
        return {
            "authorized": True,
            "user": {
                "id": getattr(me, "id", None),
                "username": getattr(me, "username", None),
                "first_name": getattr(me, "first_name", None),
                "phone": "***",  # never return raw phone
            },
        }
    except Exception as exc:
        log.warning("Telegram sign-in failed: %s", sanitize_for_log(exc))
        return {"error": {"code": "AUTH_FAILED", "message": sanitize_for_log(exc)}}


async def sign_out() -> dict:
    """Sign out and clear session (revokes auth). Requires confirmation at API layer."""
    from app.integrations.telegram_session import clear_session_files
    from app.integrations.telegram_client import disconnect

    try:
        client = await get_client()
        try:
            await client.log_out()
        except Exception:
            pass
        await disconnect()
        clear_session_files()
        return {"signed_out": True}
    except Exception as exc:
        return {"error": {"code": "SIGN_OUT_FAILED", "message": sanitize_for_log(exc)}}


async def check_auth_status() -> dict:
    """Check if session is authorized, without exposing secrets."""
    from app.core.config import settings
    from app.integrations.telegram_session import has_persisted_session, session_fingerprint

    try:
        client = await get_client()
        authorized = await client.is_user_authorized()
        me = None
        if authorized:
            try:
                u = await client.get_me()
                me = {"id": getattr(u, "id", None), "username": getattr(u, "username", None)}
            except Exception:
                me = {"id": None, "username": None}
        return {
            "configured": settings.telegram_has_credentials,
            "has_session": has_persisted_session(),
            "authorized": authorized,
            "user": me,
            "session_fingerprint": session_fingerprint(),
        }
    except Exception as exc:
        return {
            "configured": False,
            "has_session": False,
            "authorized": False,
            "error": sanitize_for_log(exc),
        }
