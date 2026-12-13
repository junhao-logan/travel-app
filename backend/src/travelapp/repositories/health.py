"""Database reachability check (the only database query outside a module's repository)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def ping(session: AsyncSession) -> None:
    """Raise if the database cannot answer a trivial query."""
    await session.execute(text("SELECT 1"))
