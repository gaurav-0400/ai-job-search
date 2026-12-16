from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class User(Base):
    """Registered user account with optional per-user LLM settings."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # Per-user LLM configuration ("any key will work")
    llm_provider: Mapped[str] = mapped_column(String(50), default="groq", nullable=False)
    llm_model: Mapped[str] = mapped_column(String(120), default="openai/gpt-oss-120b", nullable=False)
    llm_base_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    llm_api_key_encrypted: Mapped[str] = mapped_column(Text, default="", nullable=False)

    reset_code_hash: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    reset_code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reset_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    profile = relationship("CandidateProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    jobs = relationship("JobPosting", back_populates="user", cascade="all, delete-orphan")
    applications = relationship("Application", back_populates="user", cascade="all, delete-orphan")
