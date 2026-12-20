"""Process-level settings, read from environment variables and an optional `.env` file.

User-editable settings (budgets, models, sync interval...) live in the database instead,
see `app.settings`.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    return Path.home() / ".local" / "share" / "subfeed"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_prefix="SUBFEED_", extra="ignore"
    )

    host: str = "127.0.0.1"
    port: int = 8000
    # The Vite dev server; in production the API serves the built frontend itself.
    frontend_origin: str = "http://localhost:5173"
    data_dir: Path = Field(default_factory=_default_data_dir)
    database_url: str | None = None
    # Hosts accepted in the Host header (DNS-rebinding protection, see plan §9a).
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    # Disable the X-App-Token check (tests only).
    disable_app_token: bool = False
    start_scheduler: bool = True
    # "auto" uses the OS keyring when a real backend exists, else a 0600 file.
    secret_backend: str = "auto"

    # Google OAuth "Desktop app" client (option A: registered once, shipped with the app).
    google_client_id: str = ""
    google_client_secret: str = ""

    # Local models (optional fallback): Ollama's API and context size for each request.
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_num_ctx: int = 8192

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.data_dir / 'subfeed.db'}"

    @property
    def api_origin(self) -> str:
        return f"http://localhost:{self.port}"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings
