from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    ha_token: str = ""
    ha_url: str = "http://localhost:8123"
    # HA OS / Supervised installs inject this automatically into the Core process
    supervisor_token: str = ""

    @property
    def effective_token(self) -> str:
        """Return HA_TOKEN if set, otherwise fall back to SUPERVISOR_TOKEN."""
        return self.ha_token or self.supervisor_token
