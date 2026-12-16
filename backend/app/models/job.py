from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class JobPosting(Base):
    """Per-user scraped/imported job posting and triage score."""

    __tablename__ = "job_postings"
    __table_args__ = (UniqueConstraint("user_id", "job_key", name="uq_user_job_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    job_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    portal: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    employment_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    posted_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    deadline: Mapped[str | None] = mapped_column(String(32), nullable=True)

    raw_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cleaned_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    guard_verdict: Mapped[str] = mapped_column(String(255), default="clean", nullable=False)
    guard_findings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    # Triage / Rank state
    status: Mapped[str] = mapped_column(String(32), default="new", nullable=False)
    rank_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rank_verdict: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dimension_scores: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    location_verdict: Mapped[str | None] = mapped_column(String(16), nullable=True)
    language_gate: Mapped[str | None] = mapped_column(String(16), nullable=True)
    language_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    eligibility_gate: Mapped[str | None] = mapped_column(String(16), nullable=True)
    eligibility_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    strengths: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    gaps: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    ranked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="jobs")
    applications = relationship("Application", back_populates="job", cascade="all, delete-orphan")
