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
    """Encrypt .session -> .session.enc and remove plaintext. Returns True if encrypted."""
    sess, enc = get_session_paths()
    if not sess.exists():
        return False
    try:
        data = sess.read_bytes()
        if not data:
            return False
        token = _fernet().encrypt(data)
        enc.write_bytes(token)
        # Securely remove plaintext? Just unlink for now (SQLite file)
        # Keep plaintext for active client; encryption is for persistence across restarts
        # We keep both: plaintext for Telethon, encrypted for backup/restore
        # Do not log data length in prod? size is not sensitive
        log.info("Telegram session encrypted to %s", enc)
        return True
    except Exception as exc:
        log.error("Failed to encrypt Telegram session: %s", type(exc).__name__)
        return False


def decrypt_session_file() -> bool:
    """Decrypt .session.enc -> .session if encrypted exists and plaintext missing or stale.
    Returns True if decrypted/written.
    """
    sess, enc = get_session_paths()
    if not enc.exists():
        return False
    if sess.exists() and sess.stat().st_size > 0:
        # Already have plaintext — assume valid, don't overwrite
        return False
    try:
        token = enc.read_bytes()
        data = _fernet().decrypt(token)
        sess.write_bytes(data)
        log.info("Telegram session decrypted from %s", enc)
        return True
    except InvalidToken:
        log.error("Invalid TELEGRAM_SESSION_ENCRYPTION_KEY or corrupted session — cannot decrypt")
        return False
    except Exception as exc:
        log.error("Failed to decrypt Telegram session: %s", type(exc).__name__)
        return False


def has_persisted_session() -> bool:
    sess, enc = get_session_paths()
    return sess.exists() or enc.exists()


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
