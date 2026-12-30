from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://omnifind:omnifind_dev@db:5432/omnifind"
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"
    local_workspace_root: str = "/workspace"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768
    google_api_key: str = ""
    # GitHub MCP — fine-grained PAT, least privilege, selected repos only.
    # Token is loaded via env and never returned to LLM/logs/source.
    github_pat: str = ""
    github_repos: str = ""  # comma-separated "owner/repo" allowlist, empty = no restriction (global: works for any PAT)
    github_mcp_url: str = "http://github-mcp:8082/mcp"
    github_user: str = ""  # optional override for authenticated user login; auto-resolved from PAT if empty

    # Google Drive — OAuth 2.0 + MCP + indexing (official remote MCP)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8001/drive/auth/callback"
    # Official Google Drive MCP — https://drivemcp.googleapis.com/mcp/v1 (requires OAuth client marked "Use for AI agent" + drive.readonly + drive.file)
    # For local dev without internet, fallback to shared local MCP http://mcp:8002/mcp is still available via code path
    google_drive_mcp_url: str = "https://drivemcp.googleapis.com/mcp/v1"
    drive_encryption_key: str = ""  # Fernet 32-byte base64; generate via: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    drive_sync_interval_seconds: int = 300
    drive_chunk_size: int = 10

    @property
    def github_has_pat(self) -> bool:
        return bool(self.github_pat.strip())

    @property
    def github_repo_list(self) -> list[str]:
        if not self.github_repos.strip():
            return []
        return [r.strip() for r in self.github_repos.split(",") if r.strip()]

    @property
    def drive_has_oauth(self) -> bool:
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    @property
    def drive_has_encryption(self) -> bool:
        return bool(self.drive_encryption_key.strip())

    # Gmail — OAuth 2.0 + official Gmail MCP (https://gmailmcp.googleapis.com/mcp/v1) + indexing
    # Reuses the same Google Cloud project/client as Drive when GMAIL_* are empty
    # (client must have BOTH redirect URIs registered and "Use for AI agent" checked).
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = "http://localhost:8001/gmail/auth/callback"
    gmail_mcp_url: str = "https://gmailmcp.googleapis.com/mcp/v1"
    gmail_encryption_key: str = ""  # Fernet; falls back to drive_encryption_key if empty
    gmail_pubsub_topic: str = ""  # projects/<project>/topics/<topic> for Gmail watch
    gmail_undo_send_seconds: int = 30
    gmail_max_attachment_mb: int = 25
    gmail_sync_interval_seconds: int = 300
    gmail_history_page_size: int = 100

    @property
    def gmail_effective_client_id(self) -> str:
        return self.gmail_client_id.strip() or self.google_client_id.strip()

    @property
    def gmail_effective_client_secret(self) -> str:
        return self.gmail_client_secret.strip() or self.google_client_secret.strip()

    @property
    def gmail_has_oauth(self) -> bool:
        return bool(self.gmail_effective_client_id and self.gmail_effective_client_secret)

    @property
    def gmail_effective_encryption_key(self) -> str:
        return self.gmail_encryption_key.strip() or self.drive_encryption_key.strip()

    # Web Research — Tavily API
    tavily_api_key: str = ""
    tavily_api_base: str = "https://api.tavily.com"
    tavily_search_depth: str = "basic"  # basic | advanced
    tavily_max_results: int = 5
    tavily_include_answer: bool = False

    @property
    def tavily_has_key(self) -> bool:
        return bool(self.tavily_api_key.strip())

    # Telegram Personal Account — MTProto via Telethon
    telegram_api_id: str = ""
    telegram_api_hash: str = ""
    telegram_session_encryption_key: str = ""
    # Shared path: mounted via Docker volume telegram_sessions -> /data/telegram
    # Env override allowed for local dev without Docker
    telegram_session_path: str = "/data/telegram/omnifind_telegram.session"
    telegram_encrypted_session_path: str = "/data/telegram/omnifind_telegram.session.enc"
    telegram_mcp_url: str = "http://telegram-mcp:8084/mcp"
    telegram_download_dir: str = "/data/telegram/downloads"
    telegram_rate_limit_delay: float = 1.0
    telegram_max_file_size_mb: int = 100

    @property
    def telegram_has_credentials(self) -> bool:
        return bool(self.telegram_api_id.strip() and self.telegram_api_hash.strip())

    @property
    def telegram_has_encryption(self) -> bool:
        return bool(self.telegram_session_encryption_key.strip())


settings = Settings()
