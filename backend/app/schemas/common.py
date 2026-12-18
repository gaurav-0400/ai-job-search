from datetime import datetime
from typing import Any
from pydantic import BaseModel, EmailStr, Field


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=12)
    new_password: str = Field(min_length=6, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    llm_provider: str
    llm_model: str
    llm_base_url: str
    has_api_key: bool
    masked_api_key: str

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- LLM Settings ("any key will work") ---
class LLMSettingsUpdate(BaseModel):
    llm_provider: str = Field(pattern="^(groq|openai|gemini|openrouter|custom)$")
    llm_model: str = Field(min_length=1, max_length=120)
    llm_base_url: str = ""
    llm_api_key: str | None = None


class LLMTestRequest(BaseModel):
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None


# --- Candidate Profile ---
class SpokenLanguageItem(BaseModel):
    language: str
    level: str
    notes: str = ""


class EducationItem(BaseModel):
    degree: str
    period: str = ""
    institution: str = ""
    details: str = ""


class ExperienceItem(BaseModel):
    title: str
    company: str
    period: str = ""
    location: str = ""
    bullets: list[str] = Field(default_factory=list)


class ProjectItem(BaseModel):
    name: str
    tech_stack: str = ""
    github_url: str = ""
    live_url: str = ""
    bullets: list[str] = Field(default_factory=list)


class ATSSourceItem(BaseModel):
    provider: str = Field(
        pattern="^(greenhouse|lever|ashby|zohorecruit|keka|smartrecruiters|workable|recruitee)$"
    )
    slug: str = Field(min_length=1, max_length=120)
    company_name: str = ""
    enabled: bool = True


class ProfilePayload(BaseModel):
    full_name: str = ""
    headline: str = ""
    summary: str = ""
    location: str = ""
    phone: str = ""
    email: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    employment_status: str = ""
    work_authorization: str = ""
    permit_limits: str = ""
    cv_language: str = "English"
    spoken_languages: list[SpokenLanguageItem] = Field(default_factory=list)
    target_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    open_to_relocation: bool = True
    deal_breakers: list[str] = Field(default_factory=list)
    career_goals: list[str] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    skills: dict[str, Any] = Field(default_factory=dict)
    certifications: list[str] = Field(default_factory=list)
    behavioral_notes: str = ""
    ats_sources: list[ATSSourceItem] = Field(default_factory=list)


class ProfileOut(ProfilePayload):
    id: str
    user_id: str
    raw_cv_text: str = ""
    updated_at: datetime

    model_config = {"from_attributes": True}


# --- Jobs ---
class ScrapeRequest(BaseModel):
    ats_sources: list[ATSSourceItem] = Field(default_factory=list)
    include_ats_boards: bool = True
    include_remoteok: bool = False
    include_arbeitnow: bool = False
    include_portals_search: bool = False
    search_provider: str = ""
    search_api_key: str = ""
    india_only: bool = True
    location_keywords: list[str] = Field(default_factory=list)
    max_experience_years: int | None = Field(default=3, ge=0, le=20)
    skip_senior_titles: bool = True
    match_target_roles: bool = True
    require_priority_stack: bool = True
    max_age_days: int | None = Field(default=10, ge=1, le=365)
    limit_per_source: int = Field(default=50, ge=1, le=100)


class ImportJobRequest(BaseModel):
    url: str = ""
    title: str = ""
    company: str = ""
    location: str = ""
    raw_text: str = ""


class RankRequest(BaseModel):
    job_ids: list[str] = Field(default_factory=list)
    limit: int = Field(default=10, ge=1, le=30)
    rerank_all: bool = False


class JobOut(BaseModel):
    id: str
    job_key: str
    title: str
    company: str
    location: str
    url: str
    source: str
    portal: str
    employment_type: str | None
    posted_date: str | None
    deadline: str | None
    cleaned_description: str
    guard_verdict: str
    guard_findings: dict[str, Any]
    status: str
    rank_score: int | None
    rank_verdict: str | None
    dimension_scores: dict[str, Any]
    location_verdict: str | None
    language_gate: str | None
    language_note: str | None
    eligibility_gate: str | None
    eligibility_note: str | None
    strengths: list[str]
    gaps: list[str]
    matched_skills: list[str] = Field(default_factory=list)
    priority_score: int = 0
    created_at: datetime
    ranked_at: datetime | None

    model_config = {"from_attributes": True}


# --- Applications ---
class EvaluateRequest(BaseModel):
    job_id: str


class DraftRequest(BaseModel):
    job_id: str
    compile_pdf: bool = True
    include_form_answers: bool = True


class OutcomeUpdateRequest(BaseModel):
    status: str = Field(
        pattern="^(drafted|applied|interview|offer|rejected|offer_declined|no_response)$"
    )
    notes: str | None = None


class InterviewPrepRequest(BaseModel):
    stage: str = "Technical + Behavioral"


class ApplicationOut(BaseModel):
    id: str
    job_id: str
    status: str
    fit_score: int | None
    fit_verdict: str | None
    evaluation_report: dict[str, Any]
    cv_latex: str
    cover_letter_latex: str
    cv_pdf_path: str
    cover_letter_pdf_path: str
    reviewer_feedback: dict[str, Any]
    echo_traps: list[dict[str, Any]]
    ats_report: dict[str, Any]
    form_answers: dict[str, Any]
    interview_prep: dict[str, Any]
    notes: str
    applied_at: datetime | None
    created_at: datetime
    updated_at: datetime
    job: JobOut | None = None

    model_config = {"from_attributes": True}
