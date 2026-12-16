from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class CandidateProfile(Base):
    """Structured multi-user candidate profile (source of truth for grounding)."""

    __tablename__ = "candidate_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )

    # Identity
    full_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    headline: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    location: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    phone: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    linkedin_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    github_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    employment_status: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    # Gates & Preferences
    work_authorization: Mapped[str] = mapped_column(Text, default="", nullable=False)
    permit_limits: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cv_language: Mapped[str] = mapped_column(String(64), default="English", nullable=False)
    spoken_languages: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    target_roles: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_locations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    work_modes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    open_to_relocation: Mapped[bool] = mapped_column(default=True, nullable=False)
    deal_breakers: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    career_goals: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # CV Structured Sections (JSON arrays/objects)
    education: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    experience: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    projects: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    skills: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    certifications: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    behavioral_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    raw_cv_text: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Search source config (e.g. ATS company slugs to monitor)
    ats_sources: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", back_populates="profile")
