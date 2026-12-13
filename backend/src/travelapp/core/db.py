"""Database engine and sessions: async SQLAlchemy with the psycopg 3 driver (ADR-0013).

Only repositories run queries (docs/architecture.md section 2); they receive an
`AsyncSession` from `core/deps.get_db`, one per request.
"""

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from travelapp.core.config import Settings

DRIVER = "postgresql+psycopg"
# Seconds to wait for a new connection before giving up (psycopg option), so a
# database that is down fails fast instead of hanging requests.
CONNECT_TIMEOUT_SECONDS = 3


def sqlalchemy_url(settings: Settings) -> URL:
    """DATABASE_URL (postgresql:// or postgres://) with the driver SQLAlchemy needs.

    A URL object, not a string: its repr and str hide the password.
    """
    return make_url(settings.database_url.get_secret_value()).set(drivername=DRIVER)


def create_engine(settings: Settings) -> AsyncEngine:
    """The connection pool. Created once at startup (main.lifespan), not per request."""
    return create_async_engine(
        sqlalchemy_url(settings),
        # Check a pooled connection before use, so a database restart does not
        # fail the next request with a dead connection.
        pool_pre_ping=True,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: objects stay readable after commit without
    # another query (an implicit query would fail outside `await`).
    return async_sessionmaker(engine, expire_on_commit=False)
