"""API v1 router registration."""

from fastapi import APIRouter

from app.api.v1.activities import router as activities_router
from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.colleges import router as colleges_router
from app.api.v1.contacts import router as contacts_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.engagements import router as engagements_router
from app.api.v1.enquiries import router as enquiries_router
from app.api.v1.events import router as events_router
from app.api.v1.mous import router as mous_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.rosters import router as rosters_router
from app.api.v1.students import router as students_router
from app.api.v1.users import router as users_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(colleges_router)
api_v1_router.include_router(contacts_router)
api_v1_router.include_router(mous_router)
api_v1_router.include_router(enquiries_router)
api_v1_router.include_router(activities_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(students_router)
api_v1_router.include_router(engagements_router)
api_v1_router.include_router(rosters_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(audit_router)
