"""Configuration, read from environment variables and an optional .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_repo_root(start: Path | None = None) -> Path:
    """Walk up from ``start`` to the folder that holds ``packages/exam-configs``."""
    here = (start or Path.cwd()).resolve()
    for folder in [here, *here.parents]:
        if (folder / "packages" / "exam-configs").is_dir():
            return folder
    return here


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(find_repo_root() / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Database. PostgreSQL in normal use; SQLite works for a quick local run.
    # A hosted database's own connection string ("postgres://...") can be pasted as it is.
    database_url: str = "postgresql+psycopg://prepmitra:prepmitra@localhost:5432/prepmitra"

    # Bring the tables and exam settings up to date when the API starts, in place of
    # running the migrate and seed commands first. For hosts that start the API often.
    prepare_database_on_start: bool = False

    # Run the background worker inside the API process. For hosts where a separate
    # worker costs extra; leave off when `prepmitra_worker` runs as its own service.
    embedded_worker: bool = False

    # Hosts with a free plan put a service to sleep when nobody has visited for a
    # while. While the API is awake it can request these addresses (its own and
    # the website's) every few minutes during the given hours, so neither sleeps
    # in the middle of a session. Empty: off.
    keep_awake_urls: str = ""
    keep_awake_hours: str = "14:00-01:00"  # local time, may run past midnight
    keep_awake_utc_offset: str = "+05:30"  # India

    # File storage: "s3" for Cloudflare R2 (or any S3-compatible store), "local" for a folder.
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_dir: str = ".data/storage"
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    # Set only to point at a non-R2 S3 endpoint, such as MinIO.
    s3_endpoint_url: str = ""
    signed_url_seconds: int = 600

    # Sign-in.
    session_secret: str = "dev-only-secret-change-me"
    session_days: int = 30
    google_client_id: str = ""
    # Adds a no-password sign-in for local development. Never enable in production.
    auth_dev_login: bool = False
    cookie_secure: bool = False

    # AI: "openai", "fake" (offline placeholder answers) or "none".
    ai_provider: Literal["none", "fake", "openai"] = "none"
    openai_api_key: str = ""
    openai_model: str = "gpt-6.1-terra"
    openai_vision_model: str = ""
    openai_image_detail: str = "high"
    # How many AI requests run at the same time for one mock. Each is mostly waiting
    # for an answer, so a few at once shortens the wait without a bigger machine.
    ai_parallel_calls: int = 4

    # Optional prices in USD per million tokens, used only to estimate cost in the usage log.
    ai_input_price_per_million: float = 0.0
    ai_output_price_per_million: float = 0.0

    # Upload limits (working assumptions from the PRD).
    max_file_mb: int = 50
    max_pages: int = 100

    # Where the web app runs, for CORS when it calls the API directly. Several
    # addresses can be given, separated by commas.
    web_origin: str = "http://localhost:3000"

    exam_config_dir: str = ""

    @field_validator("database_url")
    @classmethod
    def _use_the_installed_driver(cls, url: str) -> str:
        """Hosts hand out ``postgres://`` or ``postgresql://`` URLs. Point them at psycopg 3."""
        url = url.strip()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @property
    def exam_config_path(self) -> Path:
        if self.exam_config_dir:
            return Path(self.exam_config_dir)
        return find_repo_root() / "packages" / "exam-configs"

    @property
    def local_storage_path(self) -> Path:
        path = Path(self.local_storage_dir)
        return path if path.is_absolute() else find_repo_root() / path

    @property
    def s3_endpoint(self) -> str:
        if self.s3_endpoint_url:
            return self.s3_endpoint_url
        return f"https://{self.r2_account_id}.r2.cloudflarestorage.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()
