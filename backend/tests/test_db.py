from collections.abc import Callable

import pytest

from travelapp.core.config import Settings
from travelapp.core.db import sqlalchemy_url


@pytest.mark.parametrize("scheme", ["postgresql", "postgres"])
def test_sqlalchemy_url_uses_the_async_psycopg_driver(
    env: Callable[..., None], scheme: str
) -> None:
    env(DATABASE_URL=f"{scheme}://u:secret@db:5432/app")
    url = sqlalchemy_url(Settings())
    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password, url.host, url.port, url.database) == (
        "u",
        "secret",
        "db",
        5432,
        "app",
    )


def test_sqlalchemy_url_hides_the_password_when_printed(settings: Settings) -> None:
    url = sqlalchemy_url(settings)
    assert "test_password" not in repr(url)
    assert "test_password" not in str(url)
