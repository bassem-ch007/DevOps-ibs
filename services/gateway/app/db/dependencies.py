from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a database session scoped to the current request."""
    session_factory = request.app.state.db_session_factory

    async with session_factory() as session:
        yield session
