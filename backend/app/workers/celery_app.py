"""Celery application configuration and Celery Beat schedule for CCRM."""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "ccrm_workers",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "check-mou-expiries-daily": {
            "task": "ccrm.check_mou_expiries",
            "schedule": crontab(hour=1, minute=0),
        },
        "check-enquiry-slas-hourly": {
            "task": "ccrm.check_enquiry_slas",
            "schedule": crontab(minute=15),
        },
        "send-follow-up-reminders-hourly": {
            "task": "ccrm.send_follow_up_reminders",
            "schedule": crontab(minute=30),
        },
        "refresh-health-scores-nightly": {
            "task": "ccrm.refresh_health_scores",
            "schedule": crontab(hour=2, minute=0),
        },
    },
)
