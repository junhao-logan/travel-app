from collections.abc import Callable

import pytest
from pydantic import ValidationError

from travelapp.core.config import PLACEHOLDER_SECRET, Settings

STRONG = "c0ffee" * 10


def production_env(env: Callable[..., None], secret: str) -> None:
    env(
        APP_ENV="production",
        DATABASE_URL=f"postgresql://travelapp:{secret}@postgres:5432/travelapp",
        REDIS_URL=f"redis://:{secret}@redis:6379/0",
        S3_SECRET_ACCESS_KEY=secret,
    )


def test_reads_settings_from_environment(settings: Settings) -> None:
    assert settings.app_env == "test"
    assert settings.log_level == "INFO"
    assert settings.site_name == "TravelApp"
    assert settings.s3_bucket == "travelapp-test"
    assert settings.database_url.get_secret_value().startswith("postgresql://")


def test_missing_required_variable_fails_with_its_name(env: Callable[..., None]) -> None:
    env(DATABASE_URL=None)
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert "database_url" in str(exc_info.value).lower()


def test_unknown_app_env_is_rejected(env: Callable[..., None]) -> None:
    env(APP_ENV="staging")
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", "mysql://u:p@db/x"),
        ("REDIS_URL", "http://:p@redis:6379/0"),
    ],
)
def test_wrong_url_scheme_is_rejected(env: Callable[..., None], name: str, value: str) -> None:
    env(**{name: value})
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert name.lower() in str(exc_info.value).lower()
    # The error names the variable but never prints the value (it holds a password).
    assert "u:p@" not in str(exc_info.value)
    assert ":6379" not in str(exc_info.value)


@pytest.mark.parametrize("scheme", ["postgresql", "postgres"])
def test_database_url_accepts_both_postgres_schemes(env: Callable[..., None], scheme: str) -> None:
    # Many hosting providers hand out postgres:// URLs.
    env(DATABASE_URL=f"{scheme}://u:secret@db:5432/app")
    assert Settings().database_url.get_secret_value() == f"{scheme}://u:secret@db:5432/app"


def test_production_refuses_example_passwords(env: Callable[..., None]) -> None:
    production_env(env, PLACEHOLDER_SECRET)
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    message = str(exc_info.value)
    for field in ("DATABASE_URL", "REDIS_URL", "S3_SECRET_ACCESS_KEY"):
        assert field in message
    # The error names the variables but never prints their values.
    assert "postgresql://" not in message


def test_production_refuses_a_single_leftover_example_password(env: Callable[..., None]) -> None:
    production_env(env, STRONG)
    env(S3_SECRET_ACCESS_KEY=PLACEHOLDER_SECRET)
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert "S3_SECRET_ACCESS_KEY" in str(exc_info.value)
    assert "DATABASE_URL" not in str(exc_info.value)


def test_production_accepts_generated_passwords(env: Callable[..., None]) -> None:
    production_env(env, STRONG)
    assert Settings().app_env == "production"


def test_development_allows_example_passwords(env: Callable[..., None]) -> None:
    env(APP_ENV="development", S3_SECRET_ACCESS_KEY=PLACEHOLDER_SECRET)
    assert Settings().app_env == "development"


def test_secrets_are_hidden_when_settings_are_printed(settings: Settings) -> None:
    printed = repr(settings) + str(settings) + str(settings.model_dump())
    assert "test_password" not in printed
