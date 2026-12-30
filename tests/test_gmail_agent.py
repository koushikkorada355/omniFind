import os

os.environ.setdefault("MUSE_API_KEY", "dummy")

from app.core.config import settings


def test_gmail_config_fallback(monkeypatch):
    monkeypatch.setattr(settings, "gmail_client_id", "")
    monkeypatch.setattr(settings, "gmail_client_secret", "")
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")
    assert settings.gmail_has_oauth is False
    # Falls back to shared GOOGLE_* client (same GCP project as Drive)
    monkeypatch.setattr(settings, "google_client_id", "gid")
    monkeypatch.setattr(settings, "google_client_secret", "gsecret")
    assert settings.gmail_has_oauth is True
    assert settings.gmail_effective_client_id == "gid"
    # Dedicated GMAIL_* takes precedence
    monkeypatch.setattr(settings, "gmail_client_id", "mid")
    assert settings.gmail_effective_client_id == "mid"


def test_gmail_encryption_fallback(monkeypatch):
    monkeypatch.setattr(settings, "gmail_encryption_key", "")
    monkeypatch.setattr(settings, "drive_encryption_key", "drive-key")
    assert settings.gmail_effective_encryption_key == "drive-key"
    monkeypatch.setattr(settings, "gmail_encryption_key", "gmail-key")
    assert settings.gmail_effective_encryption_key == "gmail-key"


def test_gmail_token_encrypt_roundtrip(monkeypatch):
    from cryptography.fernet import Fernet

    monkeypatch.setattr(settings, "gmail_encryption_key", Fernet.generate_key().decode())
    from app.integrations.gmail_auth import decrypt_token, encrypt_token

    assert decrypt_token(encrypt_token("refresh-token-123")) == "refresh-token-123"


def test_gmail_parse_message():
    import base64

    from app.services.gmail_service import parse_message

    body = base64.urlsafe_b64encode(b"Hello world").decode()
    msg = {
        "id": "m1", "threadId": "t1", "snippet": "Hello", "labelIds": ["INBOX"],
        "internalDate": "1700000000000", "historyId": 42,
        "payload": {
            "headers": [{"name": "Subject", "value": "Hi"}, {"name": "From", "value": "a@b.c"}, {"name": "To", "value": "me@x.y"}],
            "parts": [
                {"mimeType": "text/plain", "body": {"data": body}},
                {"mimeType": "application/pdf", "filename": "a.pdf", "body": {"attachmentId": "att1", "size": 123}},
            ],
        },
    }
    p = parse_message(msg)
    assert p["message_id"] == "m1" and p["thread_id"] == "t1"
    assert p["subject"] == "Hi" and p["body_text"] == "Hello world"
    assert p["attachments"] == [{"attachment_id": "att1", "filename": "a.pdf", "mime_type": "application/pdf", "size_bytes": 123}]


def test_gmail_official_tools():
    from app.integrations.gmail_mcp import OFFICIAL_TOOLS

    assert len(OFFICIAL_TOOLS) == 30
    for t in ("search_threads", "send_message", "create_draft", "get_thread", "create_filter"):
        assert t in OFFICIAL_TOOLS


def test_gmail_agent_wired():
    from omnifind.agent import root_agent
    from omnifind.agents.gmail_agent import gmail_agent

    assert gmail_agent.name == "gmail_agent"
    assert len(gmail_agent.tools) == 2  # official Gmail MCP + indexed local MCP
    assert gmail_agent.tools[1].tool_filter == [
        "gmail_hybrid_search", "gmail_find_attachments", "gmail_prepare_send", "gmail_schedule_send", "gmail_cancel_send",
    ]
    assert "gmail_agent" in [a.name for a in root_agent.sub_agents]
    assert "gmail" in root_agent.instruction.lower()
    # Safety guards must stay in instruction
    instr = gmail_agent.instruction.lower()
    assert "untrusted" in instr and "confirmation" in instr


def test_gmail_undo_send_preview_token():
    from app.mcp.server import gmail_prepare_send, gmail_schedule_send

    prev = gmail_prepare_send("a@b.c", "Subj", "Body text")
    assert prev["preview"] is True and prev["requires_confirmation"] is True
    bad = gmail_schedule_send("a@b.c", "Subj", "Body text", "wrong-token")
    assert bad.get("error") is not None or "PREVIEW_MISMATCH" in str(bad)
