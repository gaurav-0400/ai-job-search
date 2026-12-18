from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.profile import CandidateProfile
from app.models.user import User
from app.schemas.common import ProfileOut, ProfilePayload
from app.services.cv_parser import extract_pdf_text_and_links, parse_cv_to_profile
from app.services.llm_provider import LLMError, resolve_user_llm_config

router = APIRouter(prefix="/api/profile", tags=["profile"])


def get_or_create_profile(user: User, db: Session) -> CandidateProfile:
    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    if not profile:
        profile = CandidateProfile(
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            work_authorization="India",
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("", response_model=ProfileOut)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get the authenticated user's candidate profile."""
    return get_or_create_profile(current_user, db)


@router.put("", response_model=ProfileOut)
def update_profile(
    payload: ProfilePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the authenticated user's candidate profile."""
    profile = get_or_create_profile(current_user, db)
    data = payload.model_dump()
    for key, val in data.items():
        setattr(profile, key, val)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.post("/upload-cv")
async def upload_cv(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Extract text from uploaded PDF CV and parse structured profile via configured LLM."""
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    pdf_bytes = await file.read()
    if len(pdf_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="PDF file exceeds 10 MB limit.")

    try:
        raw_text, links = extract_pdf_text_and_links(pdf_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {exc}") from exc

    if not raw_text.strip():
        raise HTTPException(status_code=400, detail="No selectable text found in PDF.")

    profile = get_or_create_profile(current_user, db)
    profile.raw_cv_text = raw_text

    cfg = resolve_user_llm_config(current_user)
    parsed_with_llm = False
    llm_warning = ""
    if cfg.api_key or cfg.provider == "custom":
        try:
            parsed = await parse_cv_to_profile(raw_text, links, cfg)
            # Only populate CV-extracted fields without wiping user's existing preferences
            for field in (
                "full_name",
                "headline",
                "summary",
                "location",
                "phone",
                "email",
                "linkedin_url",
                "github_url",
                "employment_status",
                "education",
                "experience",
                "projects",
                "skills",
                "certifications",
            ):
                if parsed.get(field):
                    setattr(profile, field, parsed[field])
            if parsed.get("work_authorization") and not profile.work_authorization:
                profile.work_authorization = parsed["work_authorization"]
            if parsed.get("spoken_languages") and not profile.spoken_languages:
                profile.spoken_languages = parsed["spoken_languages"]
            if parsed.get("target_roles"):
                existing_roles = list(profile.target_roles or [])
                seen = {r.lower() for r in existing_roles}
                for role in parsed["target_roles"]:
                    if role and role.lower() not in seen:
                        existing_roles.append(role)
                        seen.add(role.lower())
                profile.target_roles = existing_roles
            parsed_with_llm = True
        except LLMError as exc:
            llm_warning = str(exc)
    else:
        llm_warning = "Raw CV text extracted. Add an LLM API key in Settings to auto-structure fields."

    db.add(profile)
    db.commit()
    db.refresh(profile)
    return {
        "profile": ProfileOut.model_validate(profile),
        "parsed_with_llm": parsed_with_llm,
        "extracted_links": links,
        "warning": llm_warning,
    }
