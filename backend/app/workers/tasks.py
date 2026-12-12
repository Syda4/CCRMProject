"""Celery async tasks with exponential backoff retries."""

import asyncio
from uuid import UUID

from app.core.database import AsyncSessionLocal
from app.services.alerts import check_enquiry_slas, check_mou_expiries, send_follow_up_reminders
from app.services.roster import process_roster_import_job
from app.services.scoring import refresh_all_college_scores
from app.workers.celery_app import celery_app


def _run_async(coro):
    """Execute an async coroutine safely inside a synchronous Celery worker."""
    return asyncio.run(coro)


@celery_app.task(
    bind=True,
    name="ccrm.process_roster_import",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def task_process_roster_import(self, job_id: str) -> dict[str, object]:
    """Process uploaded student CSV/XLSX roster asynchronously."""

    async def _runner() -> dict[str, object]:
        async with AsyncSessionLocal() as db:
            job = await process_roster_import_job(db, UUID(job_id))
            return {
                "job_id": str(job.id),
                "status": job.status,
                "total_rows": job.total_rows,
                "success_rows": job.success_rows,
                "failed_rows": job.failed_rows,
            }

    return _run_async(_runner())


@celery_app.task(
    bind=True,
    name="ccrm.check_mou_expiries",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def task_check_mou_expiries(self) -> int:
    """Scan MoUs approaching expiry and create idempotent alerts."""

    async def _runner() -> int:
        async with AsyncSessionLocal() as db:
            return await check_mou_expiries(db, celery_task_id=str(self.request.id or "manual"))

    return _run_async(_runner())


@celery_app.task(
    bind=True,
    name="ccrm.check_enquiry_slas",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def task_check_enquiry_slas(self) -> int:
    """Notify assignees of open enquiries past SLA due timestamp."""

    async def _runner() -> int:
        async with AsyncSessionLocal() as db:
            return await check_enquiry_slas(db)

    return _run_async(_runner())


@celery_app.task(
    bind=True,
    name="ccrm.send_follow_up_reminders",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def task_send_follow_up_reminders(self) -> int:
    """Send notifications for due/overdue scheduled follow-up activities."""

    async def _runner() -> int:
        async with AsyncSessionLocal() as db:
            return await send_follow_up_reminders(db)

    return _run_async(_runner())


@celery_app.task(
    bind=True,
    name="ccrm.refresh_health_scores",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def task_refresh_health_scores(self) -> int:
    """Recompute relationship_score (0-100) for all active colleges."""

    async def _runner() -> int:
        async with AsyncSessionLocal() as db:
            return await refresh_all_college_scores(db)

    return _run_async(_runner())
