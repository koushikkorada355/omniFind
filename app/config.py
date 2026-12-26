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


settings = Settings()
