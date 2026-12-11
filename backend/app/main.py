"""FastAPI application entrypoint for CCRM."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis import ping_redis
from app.core.security import create_access_token, decode_access_token, verify_password
from app.models.user import User

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Centralized College Corporate Relationship Management System (CCRM) API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


class HealthResponse(BaseModel):
    status: str
    database: str
    redis: str
    timestamp: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserRead(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    role: str
    is_active: bool


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """Resolve authenticated user from Bearer JWT token."""
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise credentials_exc
    except Exception as exc:
        raise credentials_exc from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise credentials_exc
    return user


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health_check(db: Annotated[AsyncSession, Depends(get_db)]) -> HealthResponse:
    """Verify database and Redis connectivity."""
    db_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    redis_ok = await ping_redis()
    redis_status = "ok" if redis_ok else "error"
    overall = "ok" if db_status == "ok" and redis_status == "ok" else "degraded"

    return HealthResponse(
        status=overall,
        database=db_status,
        redis=redis_status,
        timestamp=datetime.now(UTC),
    )


@app.post("/api/v1/auth/login", response_model=TokenResponse, tags=["auth"])
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Authenticate internal user and return a signed JWT access token."""
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user account")

    user.last_login_at = datetime.now(UTC)
    await db.commit()

    token = create_access_token(subject=str(user.id), role=user.role)
    return TokenResponse(access_token=token)


@app.get("/api/v1/auth/me", response_model=UserRead, tags=["auth"])
async def read_current_user(current_user: Annotated[User, Depends(get_current_user)]) -> UserRead:
    """Return the authenticated user's profile."""
    return UserRead(
        id=str(current_user.id),
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        is_active=current_user.is_active,
    )
