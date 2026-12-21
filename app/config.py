from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True)

    ANTHROPIC_API_KEY: SecretStr
    ANTHROPIC_MODEL: str = "claude-haiku-5-5"
