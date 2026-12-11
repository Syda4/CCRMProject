"""MoU lifecycle state machine and deliverable progress helpers."""

from fastapi import HTTPException, status

from app.models.enums import DeliverableStatus, MoUStatus
from app.models.mou import MoUDeliverable

ALLOWED_MOU_TRANSITIONS: dict[str, set[str]] = {
    MoUStatus.DRAFT.value: {
        MoUStatus.UNDER_REVIEW.value,
        MoUStatus.ACTIVE.value,
        MoUStatus.TERMINATED.value,
    },
    MoUStatus.UNDER_REVIEW.value: {
        MoUStatus.DRAFT.value,
        MoUStatus.ACTIVE.value,
        MoUStatus.TERMINATED.value,
    },
    MoUStatus.ACTIVE.value: {
        MoUStatus.EXPIRING_SOON.value,
        MoUStatus.EXPIRED.value,
        MoUStatus.RENEWED.value,
        MoUStatus.TERMINATED.value,
    },
    MoUStatus.EXPIRING_SOON.value: {
        MoUStatus.ACTIVE.value,
        MoUStatus.EXPIRED.value,
        MoUStatus.RENEWED.value,
        MoUStatus.TERMINATED.value,
    },
    MoUStatus.EXPIRED.value: {
        MoUStatus.RENEWED.value,
        MoUStatus.TERMINATED.value,
    },
    MoUStatus.RENEWED.value: set(),
    MoUStatus.TERMINATED.value: set(),
}


def validate_mou_transition(current_status: str, next_status: str) -> None:
    """Validate that MoU status transition is permitted by lifecycle rules."""
    if current_status == next_status:
        return
    allowed = ALLOWED_MOU_TRANSITIONS.get(current_status, set())
    if next_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid MoU status transition from '{current_status}' to '{next_status}'",
        )


def sync_deliverable_status(deliverable: MoUDeliverable) -> None:
    """Update deliverable status automatically based on completed_count vs target_count."""
    if deliverable.completed_count >= deliverable.target_count:
        deliverable.status = DeliverableStatus.FULFILLED.value
    elif deliverable.completed_count > 0:
        deliverable.status = DeliverableStatus.IN_PROGRESS.value
    else:
        deliverable.status = DeliverableStatus.PENDING.value
