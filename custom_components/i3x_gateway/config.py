from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    ha_token: str = ""
    ha_url: str = "http://localhost:8123"
    i3x_port: int = 8000
