import pytest
from sqlalchemy import text

from enterprise_agent.database import SessionFactory


@pytest.mark.asyncio
async def test_database_is_reachable() -> None:
    async with SessionFactory() as session:
        assert await session.scalar(text("SELECT 1")) == 1
