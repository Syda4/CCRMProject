"""Unit tests validating Day 1 ORM schema metadata, Alembic config, security, and OpenAPI boot."""

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.main import app
from app.models import Base


EXPECTED_TABLES = {
    "users",
    "audit_logs",
    "colleges",
    "departments",
    "institutional_contacts",
    "mous",
    "mou_deliverables",
    "mou_alert_logs",
    "enquiries",
    "follow_up_activities",
    "events",
    "event_sessions",
    "students",
    "student_engagements",
    "roster_import_jobs",
    "notifications",
}


def test_all_16_tables_registered_in_metadata() -> None:
    """Every table from CCRM_ARCHITECTURE_AND_SCHEMA.md is registered in SQLAlchemy Base.metadata."""
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES


def test_critical_indexes_and_partitioning() -> None:
    """Verify GIN, partial unique, composite indexes, and partitioned audit_logs config."""
    audit_table = Base.metadata.tables["audit_logs"]
    assert audit_table.dialect_options["postgresql"].get("partition_by") == "RANGE (created_at)"

    college_indexes = {idx.name for idx in Base.metadata.tables["colleges"].indexes}
    assert "ix_colleges_accreditation_meta_gin" in college_indexes

    contact_indexes = {idx.name for idx in Base.metadata.tables["institutional_contacts"].indexes}
    assert "uq_contacts_primary_per_college" in contact_indexes
    assert "uq_contacts_active_email_per_college" in contact_indexes

    student_indexes = {idx.name for idx in Base.metadata.tables["students"].indexes}
    assert "ix_students_skills_gin" in student_indexes
    assert "uq_students_active_roll" in student_indexes
    assert "uq_students_active_email" in student_indexes


def test_alembic_initial_revision_loads() -> None:
    """Alembic migration script directory loads cleanly with 0001_initial_ccrm_schema."""
    alembic_cfg = Config("alembic.ini")
    script = ScriptDirectory.from_config(alembic_cfg)
    heads = script.get_heads()
    assert heads == ["0001_initial_ccrm_schema"]


def test_password_hashing_and_jwt_roundtrip() -> None:
    """Argon2 password verification and JWT token roundtrip succeed."""
    hashed = hash_password("SecurePass!2026")
    assert verify_password("SecurePass!2026", hashed)
    assert not verify_password("WrongPass", hashed)

    token = create_access_token(subject="user-123", role="admin")
    payload = decode_access_token(token)
    assert payload["sub"] == "user-123"
    assert payload["role"] == "admin"


def test_fastapi_openapi_schema_generates() -> None:
    """FastAPI app boots and serves OpenAPI docs with /health and auth routes."""
    client = TestClient(app)
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    assert "/health" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/auth/me" in paths
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/users" in paths
    assert "/api/v1/users/{user_id}" in paths
    assert "/api/v1/colleges" in paths
    assert "/api/v1/colleges/{college_id}/contacts" in paths
    assert "/api/v1/mous" in paths
    assert "/api/v1/mous/{mou_id}/renew" in paths
    assert "/api/v1/enquiries/{enquiry_id}/convert-to-mou" in paths
    assert "/api/v1/enquiries/{enquiry_id}/convert-to-event" in paths
    assert "/api/v1/activities/{activity_id}/complete" in paths
    assert "/api/v1/events" in paths
    assert "/api/v1/events/{event_id}/sessions" in paths
    assert "/api/v1/events/{event_id}/registrations" in paths
    assert "/api/v1/students" in paths
    assert "/api/v1/certificates/{certificate_code}" in paths
    assert "/api/v1/colleges/{college_id}/roster-imports" in paths
    assert "/api/v1/notifications" in paths
    assert "/api/v1/dashboard/summary" in paths
    assert "/api/v1/audit-logs" in paths


def test_production_rejects_default_jwt_secret() -> None:
    """Production environment must reject default or short JWT secrets."""
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(app_env="production", _env_file=None)

    valid = Settings(
        app_env="production",
        jwt_secret_key="a-very-strong-random-production-secret-key-32chars",
        _env_file=None,
    )
    assert valid.app_env == "production"
