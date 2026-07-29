from uuid import UUID

from arq.connections import RedisSettings

from enterprise_agent.config import get_settings
from enterprise_agent.database import SessionFactory
from enterprise_agent.runtime.service import process_run, resume_after_approval


async def process_run_job(ctx: dict[str, object], run_id: str) -> None:
    async with SessionFactory() as session:
        await process_run(session, get_settings(), UUID(run_id))


async def resume_run_job(ctx: dict[str, object], run_id: str, approval_id: str) -> None:
    async with SessionFactory() as session:
        await resume_after_approval(session, get_settings(), UUID(run_id), UUID(approval_id))


class WorkerSettings:
    functions = [process_run_job, resume_run_job]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 20
    job_timeout = get_settings().max_run_seconds + 30
