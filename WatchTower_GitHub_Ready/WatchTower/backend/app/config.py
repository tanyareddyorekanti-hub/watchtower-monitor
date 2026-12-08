from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "WatchTower API"
    environment: str = "development"
    database_path: str = "/data/watchtower.db"
    api_key: str = "wt_demo_ingest_key_change_me"
    dashboard_token: str = ""
    allowed_origins: str = "http://localhost:8080,http://localhost:5173"
    retention_days: int = 14

    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_prefix="WATCHTOWER_", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
