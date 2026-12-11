"""Domain enumerations shared across ORM models and Pydantic schemas."""

from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "admin"
    PARTNERSHIP_MANAGER = "partnership_manager"
    COORDINATOR = "coordinator"
    VIEWER = "viewer"


class AuditAction(StrEnum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    STATUS_CHANGE = "STATUS_CHANGE"
    EXPORT = "EXPORT"


class CollegeType(StrEnum):
    ENGINEERING = "engineering"
    MANAGEMENT = "management"
    UNIVERSITY = "university"
    ARTS_SCIENCE = "arts_science"
    POLYTECHNIC = "polytechnic"


class CollegeTier(StrEnum):
    STRATEGIC = "strategic"
    TIER_1 = "tier_1"
    TIER_2 = "tier_2"
    PROSPECT = "prospect"


class CollegeStatus(StrEnum):
    ONBOARDING = "onboarding"
    ACTIVE = "active"
    DORMANT = "dormant"
    BLACKLISTED = "blacklisted"


class ContactRole(StrEnum):
    DECISION_MAKER = "decision_maker"
    TPO = "tpo"
    HOD = "hod"
    FACULTY_COORDINATOR = "faculty_coordinator"
    ADMIN = "admin"


class ContactStatus(StrEnum):
    ACTIVE = "active"
    LEFT_INSTITUTION = "left_institution"


class MoUType(StrEnum):
    ACADEMIC = "academic"
    PLACEMENT = "placement"
    TRAINING = "training"
    RESEARCH = "research"
    INCUBATION = "incubation"


class MoUStatus(StrEnum):
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    ACTIVE = "active"
    EXPIRING_SOON = "expiring_soon"
    EXPIRED = "expired"
    RENEWED = "renewed"
    TERMINATED = "terminated"


class DeliverableType(StrEnum):
    WORKSHOP = "workshop"
    INTERNSHIP_SEATS = "internship_seats"
    FDP = "fdp"
    PLACEMENT_DRIVE = "placement_drive"
    LAB_SETUP = "lab_setup"


class DeliverableStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    FULFILLED = "fulfilled"
    OVERDUE = "overdue"


class EnquirySource(StrEnum):
    WEBSITE = "website"
    REFERRAL = "referral"
    EVENT = "event"
    COLD_OUTREACH = "cold_outreach"
    INBOUND_EMAIL = "inbound_email"


class EnquiryType(StrEnum):
    NEW_PARTNERSHIP = "new_partnership"
    WORKSHOP_REQUEST = "workshop_request"
    CAMPUS_HIRING = "campus_hiring"
    MOU_INQUIRY = "mou_inquiry"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class EnquiryStatus(StrEnum):
    NEW = "new"
    QUALIFIED = "qualified"
    PROPOSAL_SENT = "proposal_sent"
    CONVERTED = "converted"
    LOST = "lost"


class ActivityType(StrEnum):
    CALL = "call"
    EMAIL = "email"
    MEETING = "meeting"
    CAMPUS_VISIT = "campus_visit"
    DEMO = "demo"
    NOTE = "note"


class ActivityOutcome(StrEnum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    FOLLOW_UP_NEEDED = "follow_up_needed"
    NO_RESPONSE = "no_response"


class ActivityStatus(StrEnum):
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class EventType(StrEnum):
    WORKSHOP = "workshop"
    HACKATHON = "hackathon"
    WEBINAR = "webinar"
    GUEST_LECTURE = "guest_lecture"
    FDP = "fdp"
    RECRUITMENT_DRIVE = "recruitment_drive"


class EventMode(StrEnum):
    ON_CAMPUS = "on_campus"
    VIRTUAL = "virtual"
    HYBRID = "hybrid"


class EventStatus(StrEnum):
    PLANNED = "planned"
    REGISTRATION_OPEN = "registration_open"
    ONGOING = "ongoing"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class RegistrationStatus(StrEnum):
    REGISTERED = "registered"
    WAITLISTED = "waitlisted"
    ATTENDED = "attended"
    ABSENT = "absent"
    CERTIFIED = "certified"


class JobStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL_FAILURE = "partial_failure"
    FAILED = "failed"


class NotificationCategory(StrEnum):
    MOU_EXPIRY = "mou_expiry"
    FOLLOW_UP_DUE = "follow_up_due"
    ENQUIRY_SLA = "enquiry_sla"
    IMPORT_COMPLETE = "import_complete"
