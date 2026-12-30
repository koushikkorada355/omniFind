import base64
import hashlib
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet

from app.core.config import settings
from app.integrations.telegram_session import (
    encrypt_session_file,
    decrypt_session_file,
    has_persisted_session,
    session_fingerprint,
    clear_session_files,
)


def _setup_tmp(monkeypatch, tmpdir):
    monkeypatch.setattr(settings, "telegram_session_path", str(Path(tmpdir) / "test.session"))
    monkeypatch.setattr(settings, "telegram_encrypted_session_path", str(Path(tmpdir) / "test.session.enc"))


def test_encrypt_decrypt_roundtrip(monkeypatch):
    tmpdir = tempfile.mkdtemp()
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "telegram_session_encryption_key", key)
    _setup_tmp(monkeypatch, tmpdir)
    p = Path(settings.telegram_session_path)
    p.write_bytes(b"hello-telegram-session-data")
    assert encrypt_session_file() is True
    enc = Path(settings.telegram_encrypted_session_path)
    assert enc.exists()
    # Remove plaintext and decrypt
    p.unlink()
    assert decrypt_session_file() is True
    assert p.read_bytes() == b"hello-telegram-session-data"
    # Fingerprint should be enc:...
    fp = session_fingerprint()
    assert fp.startswith("enc:")


def test_session_persistence_across_restart(monkeypatch):
    tmpdir = tempfile.mkdtemp()
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "telegram_session_encryption_key", key)
    _setup_tmp(monkeypatch, tmpdir)
    p = Path(settings.telegram_session_path)
    p.write_bytes(b"persist-test")
    encrypt_session_file()
    # Simulate restart: plaintext removed, only enc remains
    p.unlink()
    # On next startup, decrypt should restore
    assert has_persisted_session() is True
    assert decrypt_session_file() is True
    assert p.exists()
    assert p.read_bytes() == b"persist-test"


def test_decrypt_with_wrong_key_fails(monkeypatch):
    tmpdir = tempfile.mkdtemp()
    key1 = Fernet.generate_key().decode()
    key2 = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "telegram_session_encryption_key", key1)
    _setup_tmp(monkeypatch, tmpdir)
    p = Path(settings.telegram_session_path)
    p.write_bytes(b"secret-data")
    encrypt_session_file()
    p.unlink()
    monkeypatch.setattr(settings, "telegram_session_encryption_key", key2)
    assert decrypt_session_file() is False
    assert not p.exists()


def test_no_session_files(monkeypatch):
    tmpdir = tempfile.mkdtemp()
    # Use non-existent paths
    monkeypatch.setattr(settings, "telegram_session_path", tmpdir + "/nope.session")
    monkeypatch.setattr(settings, "telegram_encrypted_session_path", tmpdir + "/nope.session.enc")
    # Clear legacy files that previous tests may have mirrored
    for legacy in [Path("/tmp/omnifind_telegram.session"), Path("/tmp/omnifind_telegram.session.enc")]:
        try:
            if legacy.exists():
                legacy.unlink()
        except Exception:
            pass
        # Also clear legacy -journal etc not needed
    assert has_persisted_session() is False
    assert session_fingerprint() == "none"
    assert encrypt_session_file() is False
    assert decrypt_session_file() is False


def test_clear_session_files(monkeypatch):
    tmpdir = tempfile.mkdtemp()
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "telegram_session_encryption_key", key)
    _setup_tmp(monkeypatch, tmpdir)
    Path(settings.telegram_session_path).write_bytes(b"data")
    encrypt_session_file()
    clear_session_files()
    assert not Path(settings.telegram_session_path).exists()
    assert not Path(settings.telegram_encrypted_session_path).exists()


def test_encrypted_data_not_plaintext(monkeypatch):
    tmpdir = tempfile.mkdtemp()
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "telegram_session_encryption_key", key)
    _setup_tmp(monkeypatch, tmpdir)
    Path(settings.telegram_session_path).write_bytes(b"my-session")
    encrypt_session_file()
    enc_data = Path(settings.telegram_encrypted_session_path).read_bytes()
    assert b"my-session" not in enc_data
    # Ensure Fernet token
    assert enc_data.startswith(b"gAAAAA")
