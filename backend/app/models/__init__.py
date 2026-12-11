"""Export all ORM models so Alembic autogenerate discovers every table."""

from app.core.database import Base
from app.models.college import College, Department, InstitutionalContact
from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.event import Event, EventSession, Student, StudentEngagement
from app.models.mou import MoU, MoUAlertLog, MoUDeliverable
from app.models.operations import Notification, RosterImportJob
from app.models.user import AuditLog, User

__all__ = [
    "Base",
    "User",
    "AuditLog",
    "College",
    "Department",
    "InstitutionalContact",
    "MoU",
    "MoUDeliverable",
    "MoUAlertLog",
    "Enquiry",
    "FollowUpActivity",
    "Event",
    "EventSession",
    "Student",
    "StudentEngagement",
    "RosterImportJob",
    "Notification",
]
