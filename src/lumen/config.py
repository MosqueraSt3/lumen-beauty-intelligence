"""Runtime settings, read from environment variables (prefix ``LUMEN_``) or a local ``.env`` file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LUMEN_",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    google_maps_api_key: SecretStr | None = Field(
        default=None,
        description="Google Maps Platform key restricted to the Places API (New).",
    )
    data_dir: Path = Field(default=PROJECT_ROOT / "data")
    config_dir: Path = Field(default=PROJECT_ROOT / "config")
    brand_file: Path = Field(
        default=PROJECT_ROOT / "config" / "brand.toml",
        description="Visual identity of reports and dashboard; relative paths start at the project root.",
    )
    places_max_requests_per_run: int = Field(
        default=200,
        ge=1,
        description="Hard cap on paid API calls in one census run. Keeps usage inside the free tier.",
    )
    places_max_requests_per_minute: int = Field(
        default=30,
        ge=1,
        description="Client-side pace. Keep it below the per-minute quota set in Google Cloud.",
    )
    bookings_db_host: str = "localhost"
    bookings_db_port: int = 5432
    bookings_db_name: str = "lashes_studio"
    bookings_db_user: str = "lumen_reader"
    bookings_db_password: SecretStr | None = None
    umami_share_url: SecretStr | None = Field(
        default=None,
        description="Umami share link of the landing page (read-only stats). Anyone with it sees the stats.",
    )
    umami_api_url: str = "https://gateway-us.umami.is"
    google_oauth_client_file: Path = Field(
        default=PROJECT_ROOT / "secrets" / "google-oauth-client.json",
        description="OAuth desktop client of the Lumen Google Cloud project (git-ignored).",
    )
    google_oauth_token_file: Path = Field(
        default=PROJECT_ROOT / "secrets" / "google-oauth-token.json",
        description="Refresh token of the account that reads Search Console (git-ignored).",
    )
    google_business_token_file: Path = Field(
        default=PROJECT_ROOT / "secrets" / "google-business-token.json",
        description="Refresh token of the studio account that manages its Business Profile (git-ignored).",
    )
    instagram_token_file: Path = Field(
        default=PROJECT_ROOT / "secrets" / "instagram-token.txt",
        description="System-user token of the Meta app that reads the studio's Instagram (git-ignored).",
    )
    pseudonym_key: SecretStr | None = Field(
        default=None,
        description="HMAC secret used to pseudonymise client and staff IDs. Never commit it.",
    )
    http_timeout_seconds: float = Field(default=20.0, gt=0)

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def bookings_conninfo(self) -> str:
        password = self.bookings_db_password.get_secret_value() if self.bookings_db_password else ""
        return (
            f"host={self.bookings_db_host} port={self.bookings_db_port} dbname={self.bookings_db_name} "
            f"user={self.bookings_db_user} password={password} application_name=lumen connect_timeout=10"
        )

    @property
    def serving_dir(self) -> Path:
        return self.data_dir / "serving"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    @property
    def warehouse_path(self) -> Path:
        return self.data_dir / "warehouse" / "lumen.duckdb"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
