from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    fred_api_key: str = ""
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    brief_access_code: str = "POWER2026"
    brief_user_limit: int = 2
    brief_global_daily_limit: int = 20
    database_url: str = "sqlite:///./data/wholesale_power.db"
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000,https://fernandonuno.com"

    @property
    def cors_origin_list(self) -> List[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

    @property
    def sqlite_path(self) -> Path:
        raw = self.database_url.replace("sqlite:///", "", 1)
        p = Path(raw)
        if not p.is_absolute():
            p = (PROJECT_ROOT / p).resolve()
        return p


settings = Settings()
