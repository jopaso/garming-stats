from __future__ import annotations

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración leída del entorno. Ningún valor personal va en el código."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_path: str = "data/endurance.db"
    data_dir: str = "data"
    nutrition_api_key: str = ""
    demo_seed: bool = False
    timezone: str = Field(
        default="Europe/Madrid",
        validation_alias=AliasChoices("TIMEZONE", "TZ"),
    )
    rate_limit_per_minute: int = 60
    app_version: str = "1.0.0"
    garmin_token_dir: str = "data/garmin"
    goal_race_name: str = ""
    goal_race_date: str = ""
    goal_race_location: str = ""

    @property
    def tz(self) -> str:
        return self.timezone


def get_settings() -> Settings:
    return Settings()
