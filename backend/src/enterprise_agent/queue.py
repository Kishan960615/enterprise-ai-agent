from arq import create_pool
from arq.connections import RedisSettings

from enterprise_agent.config import get_settings


async def enqueue(function: str, *args: str) -> None:
    pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    try:
        await pool.enqueue_job(function, *args)
    finally:
        await pool.aclose()
