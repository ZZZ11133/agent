from functools import lru_cache
import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except Exception:
    pass


class Settings:
    app_name = "AI Listing Compliance Agent"
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    ai_model: str = os.getenv("AI_MODEL", "gpt-5.4-mini")
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "12"))
    policy_path: Path = BASE_DIR / "data" / "platform_policies.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
