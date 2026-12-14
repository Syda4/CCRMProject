"""Batch student roster upload and Celery job tracking endpoints."""

import logging
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, get_db
from app.core.deps import get_current_user, require_permission
from app.core.scope import assert_college_in_scope
from app.models.college import College
from app.models.enums import AuditAction, JobStatus
from app.models.event import Event
from app.models.operations import RosterImportJob
from app.models.user import User
from app.schemas.event import RosterImportJobRead
from app.services.audit import record_audit_log
from app.services.crud_helpers import get_active_or_404
from app.services.roster import process_roster_import_job
from app.workers.tasks import task_process_roster_import

router = APIRouter(tags=["roster-imports"])
logger = logging.getLogger(__name__)

IMPORT_STORAGE_DIR = Path("storage/imports")
ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xlsm"}
MAX_ROSTER_BYTES = 10 * 1024 * 1024  # 10 MB upload cap


def enqueue_roster_job(job_id: str) -> str:
    """Dispatch Celery roster import task (isolated helper for testability)."""
    async_result = task_process_roster_import.delay(job_id)
    return str(async_result.id)


async def _run_local_roster_fallback(job_id: UUID) -> None:
    """Process uploaded roster via FastAPI BackgroundTasks when Redis broker is down."""
    async with AsyncSessionLocal() as session:
        await process_roster_import_job(session, job_id)


@router.post(
    "/colleges/{college_id}/roster-imports",
    response_model=RosterImportJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_roster_import(
    college_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("rosters:import"))],
    file: UploadFile = File(...),
    event_id: UUID | None = Query(default=None),
) -> RosterImportJob:
    """Upload a CSV/XLSX student roster and enqueue Celery batch processing."""
    await assert_college_in_scope(db, actor, college_id)
    if event_id is not None:
        event = await get_active_or_404(db, Event, event_id, "Event not found")
        if event.college_id != college_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="event_id does not belong to the specified college",
            )

    safe_filename = Path(file.filename or "roster.csv").name
    suffix = Path(safe_filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only .csv, .xlsx, and .xlsm roster files are supported",
        )

    content = await file.read(MAX_ROSTER_BYTES + 1)
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded roster file is empty",
        )
    if len(content) > MAX_ROSTER_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Roster file exceeds 10 MB size limit",
        )

    IMPORT_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    job_id = uuid4()
    dest = IMPORT_STORAGE_DIR / f"{job_id}{suffix}"
    dest.write_bytes(content)

    task_id = f"pending-{job_id}"
    job = RosterImportJob(
        id=job_id,
        college_id=college_id,
        event_id=event_id,
        uploaded_by=actor.id,
        celery_task_id=task_id,
        file_url=str(dest),
        status=JobStatus.QUEUED.value,
    )
    db.add(job)
    await db.flush()

    broker_dispatched = False
    try:
        dispatched_id = enqueue_roster_job(str(job.id))
        if dispatched_id:
            job.celery_task_id = dispatched_id
            broker_dispatched = True
    except Exception as exc:
        logger.warning(
            "Celery broker unavailable (%s); falling back to FastAPI BackgroundTasks for job %s",
            type(exc).__name__,
            job.id,
        )

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="roster_import_job",
        entity_id=job.id,
        action=AuditAction.CREATE,
        diff_payload={"after": {"college_id": str(college_id), "file": safe_filename, "status": job.status}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(job)

    if not broker_dispatched:
        background_tasks.add_task(_run_local_roster_fallback, job.id)

    return job


@router.get("/roster-imports/{job_id}", response_model=RosterImportJobRead)
async def get_roster_import_status(
    job_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> RosterImportJob:
    """Check progress and row-level error report of an async roster import job."""
    job = (await db.execute(select(RosterImportJob).where(RosterImportJob.id == job_id))).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roster import job not found")
    await assert_college_in_scope(db, user, job.college_id)
    return job
