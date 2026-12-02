"""Aggregated read-only Gateway health counters for Nagios.

Run inside the Gateway container: python -m app.monitoring
No public API, job IDs, user emails, or additional PostgreSQL credentials.
"""
import asyncio
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from app.config import get_settings
from app.db.session import create_database_engine, create_session_factory
from app.jobs.models import Job
from app.messaging.models import OutboxEvent

async def snapshot():
    engine = create_database_engine(get_settings())
    try:
        factory = create_session_factory(engine)
        async with factory() as db:
            now = datetime.now(UTC)
            async def count(*filters, model=Job):
                return (await db.execute(select(func.count()).select_from(model).where(*filters))).scalar_one()
            return {
                "queued": await count(Job.status == "QUEUED"),
                "processing": await count(Job.status == "PROCESSING"),
                "failed": await count(Job.status == "FAILED"),
                "stuck_transcribing": await count(
                    Job.status == "PROCESSING", Job.stage == "TRANSCRIBING",
                    Job.stage_started_at < now - timedelta(minutes=15)
                ),
                "stuck_rendering": await count(
                    Job.status == "PROCESSING", Job.stage == "RENDERING",
                    Job.stage_started_at < now - timedelta(minutes=15)
                ),
                "email_pending": await count(
                    Job.status == "SUCCEEDED", Job.email_status.in_(("PENDING", "SENDING"))
                ),
                "email_failed": await count(Job.email_status == "FAILED"),
                "outbox_pending": await count(
                    OutboxEvent.published_at.is_(None), model=OutboxEvent
                ),
                "oldest_outbox_seconds": (
                    await db.execute(
                        select(func.extract("epoch", func.now() - func.min(OutboxEvent.created_at)))
                        .where(OutboxEvent.published_at.is_(None))
                    )
                ).scalar_one() or 0,
            }
    finally:
        await engine.dispose()

if __name__ == "__main__":
    print(json.dumps(asyncio.run(snapshot()), default=float))
