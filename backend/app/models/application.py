from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Application(Base):
    """Per-user tailored job application (evaluation, CV, cover letter, ATS, outcome, prep)."""

    __tablename__ = "applications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("job_postings.id", ondelete="CASCADE"), index=True, nullable=False
    )

    status: Mapped[str] = mapped_column(String(32), default="drafted", nullable=False)
    fit_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fit_verdict: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evaluation_report: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    # Generated documents & audit
    cv_latex: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cover_letter_latex: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cv_pdf_path: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    cover_letter_pdf_path: Mapped[str] = mapped_column(String(1000), default="", nullable=False)

    reviewer_feedback: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    echo_traps: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    ats_report: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    form_answers: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    interview_prep: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", back_populates="applications")
    job = relationship("JobPosting", back_populates="applications")
