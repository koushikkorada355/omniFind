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
    github_repos: str = ""  # comma-separated "owner/repo" allowlist, empty = no restriction in this stage
    github_mcp_url: str = "http://github-mcp:8082/mcp"

    @property
    def github_has_pat(self) -> bool:
        return bool(self.github_pat.strip())

    @property
    def github_repo_list(self) -> list[str]:
        if not self.github_repos.strip():
            return []
        return [r.strip() for r in self.github_repos.split(",") if r.strip()]


settings = Settings()
