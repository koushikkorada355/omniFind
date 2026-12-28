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

    # Google Drive — OAuth 2.0 + MCP + indexing
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8001/drive/auth/callback"
    google_drive_mcp_url: str = "http://drive-mcp:8083/mcp"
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


settings = Settings()
