"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
import os
from dotenv import load_dotenv

_ROOT_DIR = Path(__file__).resolve().parents[2]
_BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(_ROOT_DIR / ".env")
load_dotenv(_BACKEND_DIR / ".env")

SUPPORTED_LLM_PROVIDERS = ("ollama", "groq")


def _normalize_database_url(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgres://")
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    elif url.startswith("sqlite:///./"):
        rel_path = url.removeprefix("sqlite:///./")
        abs_db_path = (_ROOT_DIR / rel_path).resolve()
        url = f"sqlite:///{abs_db_path.as_posix()}"
    return url


class Settings:
    """Runtime settings for Reachout backend."""

    def __init__(self) -> None:
        raw_db_url = os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://reachout:reachout_dev_password@localhost:5432/reachout",
        )
        self.database_url = _normalize_database_url(raw_db_url)

        # Ordered LLM provider chain (e.g. "ollama,groq" locally or "groq,ollama" on live site)
        order_raw = os.getenv("LLM_PROVIDER_ORDER", "ollama,groq")
        parsed_order = [
            p.strip().lower()
            for p in order_raw.split(",")
            if p.strip().lower() in SUPPORTED_LLM_PROVIDERS
        ]
        self.llm_provider_order: list[str] = parsed_order or ["ollama", "groq"]

        # Local Ollama
        self.ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

        # Hosted OpenAI-compatible provider (e.g. Groq)
        self.llm_base_url = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
        self.llm_api_key = os.getenv("LLM_API_KEY", "").strip()
        self.llm_model = os.getenv("LLM_MODEL", "llama-3.1-8b-instant").strip()

        provider = os.getenv("EMAIL_PROVIDER", "").strip().lower()
        if not provider:
            use_mailpit = os.getenv("USE_MAILPIT", "true").lower() in {"1", "true", "yes"}
            provider = "mailpit" if use_mailpit else "smtp"
        self.email_provider = provider if provider in {"mailpit", "smtp"} else "mailpit"
        self.use_mailpit = self.email_provider == "mailpit"

        self.smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER", "")
        self.smtp_pass = os.getenv("SMTP_PASS", "")
        self.test_recipient = os.getenv("TEST_RECIPIENT", "").strip()

        self.mailpit_host = os.getenv("MAILPIT_HOST", "localhost")
        self.mailpit_port = int(os.getenv("MAILPIT_PORT", "1025"))

        origins_raw = os.getenv("CORS_ORIGINS", "http://localhost:3000")
        self.cors_origins = [o.strip() for o in origins_raw.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
