import shutil
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.application import Application
from app.models.job import JobPosting
from app.models.user import User
from app.routers.profile import get_or_create_profile
from app.schemas.common import (
    ApplicationOut,
    DraftRequest,
    EvaluateRequest,
    InterviewPrepRequest,
    OutcomeUpdateRequest,
)
from app.services.drafter import draft_and_review_application
from app.services.evaluator import evaluate_job_fit
from app.services.interview_prep import generate_interview_prep
from app.services.llm_provider import LLMError, resolve_user_llm_config
from app.services.pdf_compiler import compile_application_pdfs, verify_ats_pdf

router = APIRouter(prefix="/api/applications", tags=["applications"])


@router.get("", response_model=list[ApplicationOut])
def list_applications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List all applications belonging to the current user."""
    stmt = (
        select(Application)
        .options(joinedload(Application.job))
        .where(Application.user_id == current_user.id)
        .order_by(Application.updated_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.get("/analytics/summary")
def get_analytics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return pipeline KPIs and status breakdown for the user's dashboard."""
    jobs = list(db.scalars(select(JobPosting).where(JobPosting.user_id == current_user.id)).all())
    apps = list(db.scalars(select(Application).where(Application.user_id == current_user.id)).all())

    by_status: dict[str, int] = {}
    scores = []
    for a in apps:
        by_status[a.status] = by_status.get(a.status, 0) + 1
        if a.fit_score is not None:
            scores.append(a.fit_score)

    return {
        "total_jobs": len(jobs),
        "ranked_jobs": sum(1 for j in jobs if j.status == "ranked"),
        "total_applications": len(apps),
        "by_status": by_status,
        "avg_fit_score": round(sum(scores) / len(scores), 1) if scores else 0,
    }


@router.post("/evaluate", response_model=ApplicationOut)
async def evaluate_for_application(
    payload: EvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run deep fit evaluation for a job and create/update an Application record."""
    job = db.scalar(
        select(JobPosting).where(JobPosting.id == payload.job_id, JobPosting.user_id == current_user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    profile = get_or_create_profile(current_user, db)
    cfg = resolve_user_llm_config(current_user)
    try:
        ev = await evaluate_job_fit(profile, job, cfg, deep=True)
    except LLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    app_row = db.scalar(
        select(Application).where(Application.user_id == current_user.id, Application.job_id == job.id)
    )
    if not app_row:
        app_row = Application(user_id=current_user.id, job_id=job.id, status="drafted")
    app_row.fit_score = ev["overall_score"]
    app_row.fit_verdict = ev["verdict"]
    app_row.evaluation_report = ev
    db.add(app_row)
    db.commit()
    db.refresh(app_row)
    app_row.job = job
    return app_row


@router.post("/draft", response_model=ApplicationOut)
async def draft_application(
    payload: DraftRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run Drafter + Reviewer + LaTeX PDF Compilation + ATS Verification for a job."""
    job = db.scalar(
        select(JobPosting).where(JobPosting.id == payload.job_id, JobPosting.user_id == current_user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    profile = get_or_create_profile(current_user, db)
    cfg = resolve_user_llm_config(current_user)

    app_row = db.scalar(
        select(Application).where(Application.user_id == current_user.id, Application.job_id == job.id)
    )
    if not app_row:
        app_row = Application(user_id=current_user.id, job_id=job.id, status="drafted")
        db.add(app_row)
        db.flush()

    try:
        if not app_row.evaluation_report:
            ev = await evaluate_job_fit(profile, job, cfg, deep=True)
            app_row.fit_score = ev["overall_score"]
            app_row.fit_verdict = ev["verdict"]
            app_row.evaluation_report = ev
        drafted = await draft_and_review_application(
            profile, job, cfg, include_form_answers=payload.include_form_answers
        )
    except LLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Drafting failed: {exc}") from exc

    app_row.cv_latex = drafted["cv_latex"]
    app_row.cover_letter_latex = drafted["cover_letter_latex"]
    app_row.reviewer_feedback = drafted["reviewer_feedback"]
    app_row.echo_traps = drafted["echo_traps"]
    app_row.form_answers = drafted["form_answers"]

    if payload.compile_pdf:
        app_dir = settings.STORAGE_DIR / current_user.id / app_row.id
        comp = compile_application_pdfs(app_dir, app_row.cv_latex, app_row.cover_letter_latex)
        app_row.cv_pdf_path = comp["cv_pdf_path"]
        app_row.cover_letter_pdf_path = comp["cover_pdf_path"]
        ats = {"compile": comp}
        if comp["cv_compiled"]:
            ev_rep = app_row.evaluation_report or {}
            try:
                ats["cv_verification"] = verify_ats_pdf(
                    Path(comp["cv_pdf_path"]),
                    profile,
                    ev_rep.get("required_keywords"),
                    ev_rep.get("preferred_keywords"),
                )
            except Exception as exc:
                ats["cv_verification"] = {"verified": False, "error": str(exc)}
        app_row.ats_report = ats

    db.add(app_row)
    db.commit()
    db.refresh(app_row)
    app_row.job = job
    return app_row


@router.get("/{app_id}/cv.pdf")
def download_cv_pdf(
    app_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download the compiled CV PDF for this application."""
    app_row = db.scalar(
        select(Application).where(Application.id == app_id, Application.user_id == current_user.id)
    )
    if not app_row or not app_row.cv_pdf_path or not Path(app_row.cv_pdf_path).is_file():
        raise HTTPException(status_code=404, detail="Compiled CV PDF not available")
    return FileResponse(app_row.cv_pdf_path, media_type="application/pdf", filename="tailored_cv.pdf")


@router.get("/{app_id}/cover.pdf")
def download_cover_pdf(
    app_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download the compiled cover letter PDF for this application."""
    app_row = db.scalar(
        select(Application).where(Application.id == app_id, Application.user_id == current_user.id)
    )
    if not app_row or not app_row.cover_letter_pdf_path or not Path(app_row.cover_letter_pdf_path).is_file():
        raise HTTPException(status_code=404, detail="Compiled Cover Letter PDF not available")
    return FileResponse(
        app_row.cover_letter_pdf_path, media_type="application/pdf", filename="cover_letter.pdf"
    )


@router.patch("/{app_id}/outcome", response_model=ApplicationOut)
def update_outcome(
    app_id: str,
    payload: OutcomeUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update application status and optional dated outcome notes."""
    app_row = db.scalar(
        select(Application)
        .options(joinedload(Application.job))
        .where(Application.id == app_id, Application.user_id == current_user.id)
    )
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found")

    app_row.status = payload.status
    if payload.status == "applied" and not app_row.applied_at:
        app_row.applied_at = datetime.now(timezone.utc)
    if payload.notes is not None:
        app_row.notes = payload.notes
    db.add(app_row)
    db.commit()
    db.refresh(app_row)
    return app_row


@router.post("/{app_id}/interview-prep", response_model=ApplicationOut)
async def create_interview_prep(
    app_id: str,
    payload: InterviewPrepRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate stage-specific interview prep pack grounded in candidate profile."""
    app_row = db.scalar(
        select(Application)
        .options(joinedload(Application.job))
        .where(Application.id == app_id, Application.user_id == current_user.id)
    )
    if not app_row or not app_row.job:
        raise HTTPException(status_code=404, detail="Application not found")

    profile = get_or_create_profile(current_user, db)
    cfg = resolve_user_llm_config(current_user)
    try:
        prep = await generate_interview_prep(profile, app_row.job, payload.stage, cfg)
    except LLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    app_row.interview_prep = prep
    db.add(app_row)
    db.commit()
    db.refresh(app_row)
    return app_row


@router.delete("/{app_id}")
def delete_application(
    app_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a drafted application and its compiled PDFs while keeping the job posting."""
    app_row = db.scalar(
        select(Application).where(Application.id == app_id, Application.user_id == current_user.id)
    )
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found")
    app_dir = settings.STORAGE_DIR / current_user.id / app_row.id
    db.delete(app_row)
    db.commit()
    shutil.rmtree(app_dir, ignore_errors=True)
    return {"deleted": True}
