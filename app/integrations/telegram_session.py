"""Telegram session encryption & persistence — secure, restart-surviving.

Uses Fernet (AES-128-CBC + HMAC) with TELEGRAM_SESSION_ENCRYPTION_KEY.
Key: 32 url-safe base64 bytes. Generate via:
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

Flow:
  - Telethon writes SQLite session file at telegram_session_path
  - On disconnect / shutdown, file is encrypted to telegram_encrypted_session_path
  - On startup, encrypted file is decrypted back to .session if present
  - Raw key never logged; decrypted bytes never returned via MCP
"""

import base64
import hashlib
import logging
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

log = logging.getLogger(__name__)


def _fernet() -> Fernet:
    key = settings.telegram_session_encryption_key.strip()
    if not key:
        # Dev fallback: derive deterministic key from api_hash (not for prod)
        import hashlib as _hl

        raw = _hl.sha256((settings.telegram_api_hash or "dev-telegram-key").encode()).digest()
        key = base64.urlsafe_b64encode(raw).decode()
        log.warning("TELEGRAM_SESSION_ENCRYPTION_KEY not set — using dev fallback key (not secure for prod)")
    # Validate key format
    try:
        Fernet(key.encode() if isinstance(key, str) else key)
    except Exception as exc:
        raise ValueError("Invalid TELEGRAM_SESSION_ENCRYPTION_KEY — must be Fernet 32-byte urlsafe base64") from exc
    return Fernet(key.encode() if isinstance(key, str) else key)


def get_session_paths() -> tuple[Path, Path]:
    return Path(settings.telegram_session_path), Path(settings.telegram_encrypted_session_path)


def encrypt_session_file() -> bool:
    """Encrypt .session -> .session.enc and keep plaintext for active client."""
    sess, enc = get_session_paths()
    if not sess.exists():
        # Try legacy path
        legacy = Path("/tmp/omnifind_telegram.session")
        if legacy.exists():
            sess = legacy
        else:
            return False
    try:
        data = sess.read_bytes()
        if not data:
            return False
        _ensure_parent(enc)
        token = _fernet().encrypt(data)
        enc.write_bytes(token)
        # Also mirror to legacy for backward compat if using /data path
        try:
            legacy_enc = Path("/tmp/omnifind_telegram.session.enc")
            if str(enc) != str(legacy_enc):
                legacy_enc.parent.mkdir(parents=True, exist_ok=True)
                legacy_enc.write_bytes(token)
        except Exception:
            pass
        log.info("Telegram session encrypted to %s (size %d)", enc, len(data))
        return True
    except Exception as exc:
        log.error("Failed to encrypt Telegram session: %s", type(exc).__name__)
        return False


def _ensure_parent(p: Path) -> None:
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

def decrypt_session_file() -> bool:
    """Decrypt .session.enc -> .session.

    Always decrypt if enc exists and differs from plaintext (handles shared-volume
    case where API wrote new auth after MCP started with stale empty .session).
    Returns True if decrypted/written.
    """
    sess, enc = get_session_paths()
    # Also check legacy /tmp path for migration (if user used old default)
    legacy_sess = Path("/tmp/omnifind_telegram.session")
    legacy_enc = Path("/tmp/omnifind_telegram.session.enc")
    # If configured paths don't exist but legacy does, use legacy enc but write to configured sess
    if not enc.exists() and legacy_enc.exists():
        enc = legacy_enc
        # keep sess as configured path (migration to /data/telegram)
    if not enc.exists():
        return False
    # If legacy enc was used, ensure we migrate decrypted data to both locations
    migrated_from_legacy = (str(enc) == str(legacy_enc))
    try:
        _ensure_parent(sess)
        token = enc.read_bytes()
        data = _fernet().decrypt(token)
        # If plaintext exists, compare; overwrite if different or if plaintext is much smaller (unauthenticated)
        if sess.exists():
            try:
                existing = sess.read_bytes()
                if existing == data:
                    return False  # already identical
                # If existing is empty/small and encrypted is larger, overwrite
                # Also if enc mtime newer than sess mtime, overwrite
                try:
                    if enc.stat().st_mtime > sess.stat().st_mtime:
                        pass  # newer, overwrite
                    elif len(existing) == 0:
                        pass
                    elif existing != data:
                        # Different content — overwrite to sync shared volume
                        pass
                except Exception:
                    pass
            except Exception:
                pass
        sess.write_bytes(data)
        log.info("Telegram session decrypted from %s (size %d)", enc, len(data))
        return True
    except InvalidToken:
        log.error("Invalid TELEGRAM_SESSION_ENCRYPTION_KEY or corrupted session — cannot decrypt (key mismatch?)")
        return False
    except Exception as exc:
        log.error("Failed to decrypt Telegram session: %s", type(exc).__name__)
        return False


def has_persisted_session() -> bool:
    sess, enc = get_session_paths()
    if sess.exists() or enc.exists():
        return True
    # legacy fallback
    if Path("/tmp/omnifind_telegram.session").exists() or Path("/tmp/omnifind_telegram.session.enc").exists():
        return True
    return False


def clear_session_files() -> None:
    sess, enc = get_session_paths()
    for p in (sess, enc):
        try:
            if p.exists():
                p.unlink()
                log.info("Removed Telegram session file %s", p)
        except Exception:
            pass
    # Also remove journal
    for suffix in ("-journal", "-wal", "-shm"):
        jp = Path(str(sess) + suffix)
        if jp.exists():
            try:
                jp.unlink()
            except Exception:
                pass


def session_fingerprint() -> str:
    """Non-sensitive fingerprint for logs — SHA256 prefix of encrypted file if present."""
    _, enc = get_session_paths()
    if enc.exists():
        try:
            h = hashlib.sha256(enc.read_bytes()).hexdigest()[:12]
            return f"enc:{h}"
        except Exception:
            return "enc:unknown"
    sess, _ = get_session_paths()
    if sess.exists():
        try:
            h = hashlib.sha256(sess.read_bytes()).hexdigest()[:12]
            return f"plain:{h}"
        except Exception:
            return "plain:unknown"
    return "none"
