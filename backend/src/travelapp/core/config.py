"""Application settings, read once from environment variables (pydantic-settings).

Every variable is listed in `.env.example` (docs/architecture.md section 7).
Settings are validated at startup, so a missing or malformed variable stops the
process immediately with the variable's name instead of failing on first use.
"""

from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "test", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

# The password used throughout `.env.example`. Fine locally, never in production.
PLACEHOLDER_SECRET = "dev_only_change_me"  # noqa: S105  # the value we refuse, not a secret


class Settings(BaseSettings):
    """All runtime configuration. Field `foo_bar` is read from env var `FOO_BAR`."""

    # Environment variables only. `.env` is loaded by Docker Compose, not by
    # the app, so the same image behaves the same on any host (ADR-0007).
    # hide_input_in_errors: a validation error must name the variable but never
    # print its value (DATABASE_URL and REDIS_URL contain passwords).
    model_config = SettingsConfigDict(extra="ignore", frozen=True, hide_input_in_errors=True)

    app_env: AppEnv
    log_level: LogLevel = "INFO"
    site_name: str

    # SecretStr hides the value in repr/str/logs; read it with .get_secret_value().
    database_url: SecretStr
    redis_url: SecretStr

    s3_endpoint_url: str
    s3_region: str
    s3_access_key_id: str
    s3_secret_access_key: SecretStr
    s3_bucket: str

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @field_validator("database_url")
    @classmethod
    def _check_database_scheme(cls, value: SecretStr) -> SecretStr:
        # postgres:// is what many hosting providers hand out; core/db.py
        # turns either form into the SQLAlchemy driver URL.
        if not value.get_secret_value().startswith(("postgresql://", "postgres://")):
            raise ValueError("must start with postgresql:// or postgres://")
        return value

    @field_validator("redis_url")
    @classmethod
    def _check_redis_scheme(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(("redis://", "rediss://")):
            raise ValueError("must start with redis:// or rediss://")
        return value

    @model_validator(mode="after")
    def _refuse_example_secrets_in_production(self) -> Self:
        if not self.is_production:
            return self
        secrets = {
            "DATABASE_URL": self.database_url,
            "REDIS_URL": self.redis_url,
            "S3_SECRET_ACCESS_KEY": self.s3_secret_access_key,
        }
        leftovers = [
            name
            for name, secret in secrets.items()
            if PLACEHOLDER_SECRET in secret.get_secret_value()
        ]
        if leftovers:
            # Names only: the error must never print the secret values.
            raise ValueError(
                "production refuses the example password from .env.example in: "
                + ", ".join(leftovers)
                + ". Generate new ones with `openssl rand -hex 32`."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """The process-wide settings, read from the environment on first call."""
    return Settings()  # values come from the environment
