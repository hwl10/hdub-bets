"""App settings, read from environment variables / the .env file.

Secrets (API keys) belong in .env, which is gitignored. Never hard-code them here.
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Always bind to localhost so nothing outside this Mac can reach the app.
# Deliberately NOT configurable.
HOST = "127.0.0.1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_prefix="HDUB_",
        extra="ignore",
    )

    port: int = 8765
    db_path: Path = PROJECT_ROOT / "data" / "hdub.db"

    # Fetch new data automatically when the app starts (set false to only use the button).
    sync_on_startup: bool = True

    # Stop the server when the last dashboard tab closes. "HDub Bets.app" turns this on.
    auto_stop: bool = False

    # Future: odds / line providers. Leave empty until you add a key in .env.
    odds_api_key: str = ""


settings = Settings()
