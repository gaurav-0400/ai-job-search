from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Ai-Job_Search"
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/ai_job_search"
    SECRET_KEY: str = "dev-insecure-secret-key-change-before-production-32chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DEFAULT_LLM_PROVIDER: str = "groq"
    DEFAULT_LLM_API_KEY: str = ""
    DEFAULT_LLM_MODEL: str = "openai/gpt-oss-120b"
    DEFAULT_LLM_BASE_URL: str = ""

    # Optional Web Search API for automated 9-Indian-portal discovery (tavily | serper)
    SEARCH_PROVIDER: str = "none"
    SEARCH_API_KEY: str = ""

    # Email delivery for Forgot Password (auto | brevo | resend | smtp)
    EMAIL_PROVIDER: str = "auto"
    EMAIL_API_KEY: str = ""
    EMAIL_FROM: str = ""

    # Optional SMTP configuration (works locally; Render free tier blocks ports 465/587)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True

    LUALATEX_BIN: str = "lualatex"
    XELATEX_BIN: str = "xelatex"
    STORAGE_DIR: Path = BASE_DIR / "storage"
    TEMPLATES_DIR: Path = BASE_DIR / "templates"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
settings.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
