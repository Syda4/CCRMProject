"""Batch student roster CSV/XLSX validation, deduplication, and ingestion service."""

import csv
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import UUID

import openpyxl
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import JobStatus, NotificationCategory, RegistrationStatus
from app.models.event import Student, StudentEngagement
from app.models.operations import Notification, RosterImportJob

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _read_roster_rows(file_path: Path) -> list[dict[str, Any]]:
    """Load tabular student rows from CSV or XLSX file."""
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
            return [dict(row) for row in csv.DictReader(fh)]
    if suffix in (".xlsx", ".xlsm"):
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        try:
            sheet = wb.active
            rows_iter = sheet.iter_rows(values_only=True)
            headers_raw = next(rows_iter, None)
            if not headers_raw:
                return []
            headers = [str(h).strip() if h is not None else "" for h in headers_raw]
            return [dict(zip(headers, values, strict=False)) for values in rows_iter]
        finally:
            wb.close()
    raise ValueError(f"Unsupported roster file format: '{suffix}'")


def _parse_skills(raw_skills: Any) -> list[str]:
    if not raw_skills:
        return []
    return [part.strip() for part in str(raw_skills).split(",") if part.strip()]


async def process_roster_import_job(db: AsyncSession, job_id: UUID) -> RosterImportJob:
    """Validate and upsert students from a queued RosterImportJob."""
    job = (await db.execute(select(RosterImportJob).where(RosterImportJob.id == job_id))).scalar_one()
    job.status = JobStatus.PROCESSING.value
    await db.flush()

    file_path = Path(job.file_url)
    errors: list[dict[str, Any]] = []
    success_count = 0

    try:
        rows = _read_roster_rows(file_path)
    except Exception as exc:
        job.status = JobStatus.FAILED.value
        job.error_report = [{"row": 0, "reason": str(exc)}]
        job.completed_at = datetime.now(UTC)
        await db.commit()
        return job

    job.total_rows = len(rows)
    seen_rolls: set[str] = set()
    seen_emails: set[str] = set()

    for idx, raw in enumerate(rows, start=2):  # 1-indexed header -> data starts at row 2
        roll = str(raw.get("roll_number") or "").strip()
        full_name = str(raw.get("full_name") or "").strip()
        email = str(raw.get("email") or "").strip().lower()
        grad_raw = raw.get("graduation_year")

        if not roll or not full_name or not email or not EMAIL_RE.match(email):
            errors.append({"row": idx, "reason": "Missing/invalid roll_number, full_name, or email"})
            continue

        try:
            grad_year = int(str(grad_raw).strip())
            if not (2000 <= grad_year <= 2100):
                raise ValueError("out of range")
        except Exception:
            errors.append({"row": idx, "reason": f"Invalid graduation_year: '{grad_raw}'"})
            continue

        cgpa_val: Decimal | None = None
        raw_cgpa = raw.get("cgpa")
        if raw_cgpa is not None and str(raw_cgpa).strip() != "":
            try:
                cgpa_val = Decimal(str(raw_cgpa).strip())
                if cgpa_val < Decimal("0.00") or cgpa_val > Decimal("10.00"):
                    raise ValueError("out of bounds")
            except (InvalidOperation, ValueError):
                errors.append({"row": idx, "reason": f"Invalid cgpa: '{raw_cgpa}'"})
                continue

        if roll in seen_rolls or email in seen_emails:
            errors.append({"row": idx, "reason": "Duplicate roll_number or email inside uploaded file"})
            continue
        seen_rolls.add(roll)
        seen_emails.add(email)

        existing = (
            await db.execute(
                select(Student).where(
                    Student.college_id == job.college_id,
                    Student.deleted_at.is_(None),
                    or_(Student.roll_number == roll, Student.email == email),
                )
            )
        ).scalar_one_or_none()

        skills = _parse_skills(raw.get("skills"))
        phone = str(raw.get("phone")).strip() if raw.get("phone") else None

        if existing is None:
            student = Student(
                college_id=job.college_id,
                roll_number=roll,
                full_name=full_name,
                email=email,
                phone=phone,
                graduation_year=grad_year,
                cgpa=cgpa_val,
                skills=skills,
            )
            db.add(student)
            await db.flush()
        else:
            student = existing
            student.full_name = full_name
            if phone:
                student.phone = phone
            student.graduation_year = grad_year
            if cgpa_val is not None:
                student.cgpa = cgpa_val
            if skills:
                student.skills = skills

        if job.event_id is not None:
            already_reg = (
                await db.execute(
                    select(StudentEngagement).where(
                        StudentEngagement.student_id == student.id,
                        StudentEngagement.event_id == job.event_id,
                    )
                )
            ).scalar_one_or_none()
            if already_reg is None:
                db.add(
                    StudentEngagement(
                        student_id=student.id,
                        event_id=job.event_id,
                        registration_status=RegistrationStatus.REGISTERED.value,
                    )
                )

        success_count += 1

    job.success_rows = success_count
    job.failed_rows = len(errors)
    job.error_report = errors
    job.completed_at = datetime.now(UTC)
    if job.failed_rows == 0:
        job.status = JobStatus.COMPLETED.value
    elif job.success_rows > 0:
        job.status = JobStatus.PARTIAL_FAILURE.value
    else:
        job.status = JobStatus.FAILED.value

    db.add(
        Notification(
            user_id=job.uploaded_by,
            category=NotificationCategory.IMPORT_COMPLETE.value,
            title="Roster Import Finished",
            message=(
                f"Roster job finished with status '{job.status}': "
                f"{job.success_rows} succeeded, {job.failed_rows} failed."
            ),
            entity_ref={"type": "roster_import_job", "id": str(job.id)},
        )
    )
    await db.commit()
    return job
