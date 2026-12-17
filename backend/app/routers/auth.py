import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import create_access_token, decrypt_secret, hash_password, mask_secret, verify_password
from app.models.profile import CandidateProfile
from app.models.user import User
from app.schemas.common import (
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from app.services.email_service import is_smtp_configured, send_password_reset_email

router = APIRouter(prefix="/api/auth", tags=["auth"])


def serialize_user(user: User) -> UserOut:
    key_plain = decrypt_secret(user.llm_api_key_encrypted)
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        llm_provider=user.llm_provider,
        llm_model=user.llm_model,
        llm_base_url=user.llm_base_url,
        has_api_key=bool(key_plain or settings.DEFAULT_LLM_API_KEY),
        masked_api_key=mask_secret(key_plain) if key_plain else ("server-env-key" if settings.DEFAULT_LLM_API_KEY else ""),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Register a new user and initialize an isolated CandidateProfile."""
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        llm_provider=settings.DEFAULT_LLM_PROVIDER or "groq",
        llm_model=settings.DEFAULT_LLM_MODEL or "openai/gpt-oss-120b",
        llm_base_url=settings.DEFAULT_LLM_BASE_URL or "",
    )
    db.add(user)
    db.flush()

    profile = CandidateProfile(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        ats_sources=[
            {"provider": "ashby", "slug": "plane", "company_name": "Plane"},
            {"provider": "ashby", "slug": "sarvam", "company_name": "Sarvam AI"},
            {"provider": "greenhouse", "slug": "yipitdata", "company_name": "YipitData"},
        ],
    )
    db.add(profile)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=serialize_user(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate an existing user and return a JWT token."""
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=serialize_user(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user."""
    return serialize_user(current_user)


def _hash_reset_code(user_id: str, code: str) -> str:
    return hashlib.sha256(f"{settings.SECRET_KEY}:{user_id}:{code.strip()}".encode("utf-8")).hexdigest()


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Verify user email exists in DB, then send a 6-digit password reset code."""
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No user found with this email.",
        )

    if not is_smtp_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email service is not configured. Add EMAIL_API_KEY + EMAIL_FROM (Brevo/Resend) or SMTP settings.",
        )

    code = f"{secrets.randbelow(900000) + 100000}"
    try:
        send_password_reset_email(user.email, user.full_name, code)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to send reset email: {exc}",
        ) from exc
    user.reset_code_hash = _hash_reset_code(user.id, code)
    user.reset_code_expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
    user.reset_attempts = 0
    db.add(user)
    db.commit()

    return {"message": "A 6-digit reset code has been sent to your email."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Verify 6-digit SMTP reset code and update user's password."""
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not user.reset_code_hash or not user.reset_code_expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset code.")

    exp = user.reset_code_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        user.reset_code_hash = ""
        user.reset_code_expires_at = None
        user.reset_attempts = 0
        db.add(user)
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset code has expired. Request a new one.")

    if user.reset_attempts >= 5:
        user.reset_code_hash = ""
        user.reset_code_expires_at = None
        db.add(user)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Too many incorrect attempts. Please request a new reset code.",
        )

    expected = _hash_reset_code(user.id, payload.code)
    if not hmac.compare_digest(user.reset_code_hash, expected):
        user.reset_attempts += 1
        db.add(user)
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset code.")

    user.password_hash = hash_password(payload.new_password)
    user.reset_code_hash = ""
    user.reset_code_expires_at = None
    user.reset_attempts = 0
    db.add(user)
    db.commit()
    return {"message": "Password reset successful. Please sign in with your new password."}
