"""Single source of truth for backend configuration.

Every env var the app reads is declared here. Nothing else calls os.getenv / load_dotenv.
Missing required values fail at import time, so a misconfigured deploy never boots.
"""

from functools import cached_property
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Supabase
    supabase_url: str
    supabase_anon_key: SecretStr
    supabase_service_role_key: SecretStr

    # Postgres. Direct/session connection string (postgresql://...).
    database_url: SecretStr

    # OpenAI
    openai_api_key: SecretStr
    openai_chat_model: str = "gpt-4.1-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimensions: int = 1536

    # Retrieval
    retrieval_candidates: int = Field(default=30, description="rows fetched per search leg")
    retrieval_top_k: int = Field(default=8, description="passages returned after fusion")
    rrf_k: int = 60

    # Uploads (Fine Print: users bring their own documents)
    storage_bucket: str = "documents"
    max_upload_mb: int = 15
    max_pages: int = 150
    max_documents_per_user: int = 25
    max_concurrent_processing: int = 2

    # Abuse / cost guard: user questions per rolling hour
    chat_messages_per_hour: int = 40

    # Auth: comma-separated email domains allowed to use the app ("" = any verified user).
    allowed_email_domains: str = ""

    # Server
    allowed_origins: str = "http://localhost:5173"
    log_level: str = "INFO"

    @cached_property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @cached_property
    def email_domains(self) -> set[str]:
        return {d.strip().lower() for d in self.allowed_email_domains.split(",") if d.strip()}

    @cached_property
    def sqlalchemy_url(self) -> str:
        """SQLAlchemy URL for psycopg v3 (works for both the sync and async engines)."""
        url = self.database_url.get_secret_value()
        for prefix in ("postgresql+psycopg://", "postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        raise ValueError("DATABASE_URL must start with postgresql:// or postgres://")


settings = Settings()  # type: ignore[call-arg]  # values come from env
