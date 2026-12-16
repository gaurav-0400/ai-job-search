"""Initial multi-user schema for Ai-Job_Search.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("llm_provider", sa.String(length=50), nullable=False, server_default="groq"),
        sa.Column("llm_model", sa.String(length=120), nullable=False, server_default="llama-3.3-70b-versatile"),
        sa.Column("llm_base_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("llm_api_key_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("headline", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("location", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("phone", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("linkedin_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("github_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("employment_status", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("work_authorization", sa.Text(), nullable=False, server_default=""),
        sa.Column("permit_limits", sa.Text(), nullable=False, server_default=""),
        sa.Column("cv_language", sa.String(length=64), nullable=False, server_default="English"),
        sa.Column("spoken_languages", sa.JSON(), nullable=False),
        sa.Column("target_roles", sa.JSON(), nullable=False),
        sa.Column("preferred_locations", sa.JSON(), nullable=False),
        sa.Column("work_modes", sa.JSON(), nullable=False),
        sa.Column("open_to_relocation", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("deal_breakers", sa.JSON(), nullable=False),
        sa.Column("career_goals", sa.JSON(), nullable=False),
        sa.Column("education", sa.JSON(), nullable=False),
        sa.Column("experience", sa.JSON(), nullable=False),
        sa.Column("projects", sa.JSON(), nullable=False),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("certifications", sa.JSON(), nullable=False),
        sa.Column("behavioral_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("raw_cv_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("ats_sources", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_candidate_profiles_user_id", "candidate_profiles", ["user_id"], unique=True)

    op.create_table(
        "job_postings",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_key", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("company", sa.String(length=255), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("url", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("source", sa.String(length=64), nullable=False, server_default="manual"),
        sa.Column("portal", sa.String(length=64), nullable=False, server_default="manual"),
        sa.Column("employment_type", sa.String(length=64), nullable=True),
        sa.Column("posted_date", sa.String(length=32), nullable=True),
        sa.Column("deadline", sa.String(length=32), nullable=True),
        sa.Column("raw_description", sa.Text(), nullable=False, server_default=""),
        sa.Column("cleaned_description", sa.Text(), nullable=False, server_default=""),
        sa.Column("guard_verdict", sa.String(length=255), nullable=False, server_default="clean"),
        sa.Column("guard_findings", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="new"),
        sa.Column("rank_score", sa.Integer(), nullable=True),
        sa.Column("rank_verdict", sa.String(length=64), nullable=True),
        sa.Column("dimension_scores", sa.JSON(), nullable=False),
        sa.Column("location_verdict", sa.String(length=16), nullable=True),
        sa.Column("language_gate", sa.String(length=16), nullable=True),
        sa.Column("language_note", sa.Text(), nullable=True),
        sa.Column("eligibility_gate", sa.String(length=16), nullable=True),
        sa.Column("eligibility_note", sa.Text(), nullable=True),
        sa.Column("strengths", sa.JSON(), nullable=False),
        sa.Column("gaps", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ranked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "job_key", name="uq_user_job_key"),
    )
    op.create_index("ix_job_postings_user_id", "job_postings", ["user_id"])
    op.create_index("ix_job_postings_job_key", "job_postings", ["job_key"])

    op.create_table(
        "applications",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="drafted"),
        sa.Column("fit_score", sa.Integer(), nullable=True),
        sa.Column("fit_verdict", sa.String(length=64), nullable=True),
        sa.Column("evaluation_report", sa.JSON(), nullable=False),
        sa.Column("cv_latex", sa.Text(), nullable=False, server_default=""),
        sa.Column("cover_letter_latex", sa.Text(), nullable=False, server_default=""),
        sa.Column("cv_pdf_path", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("cover_letter_pdf_path", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("reviewer_feedback", sa.JSON(), nullable=False),
        sa.Column("echo_traps", sa.JSON(), nullable=False),
        sa.Column("ats_report", sa.JSON(), nullable=False),
        sa.Column("form_answers", sa.JSON(), nullable=False),
        sa.Column("interview_prep", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_applications_user_id", "applications", ["user_id"])
    op.create_index("ix_applications_job_id", "applications", ["job_id"])


def downgrade() -> None:
    op.drop_table("applications")
    op.drop_table("job_postings")
    op.drop_table("candidate_profiles")
    op.drop_table("users")
