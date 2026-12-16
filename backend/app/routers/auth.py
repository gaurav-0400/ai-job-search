from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import create_access_token, decrypt_secret, hash_password, mask_secret, verify_password
from app.models.profile import CandidateProfile
from app.models.user import User
from app.schemas.common import LoginRequest, RegisterRequest, TokenResponse, UserOut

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
