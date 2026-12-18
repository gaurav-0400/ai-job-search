import asyncio
import re
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.job import JobPosting
from app.models.profile import CandidateProfile
from app.models.user import User
from app.routers.profile import get_or_create_profile
from app.schemas.common import ImportJobRequest, JobOut, RankRequest, ScrapeRequest
from app.services.evaluator import evaluate_job_fit
from app.services.job_fetcher import (
    FetchedJob,
    build_indian_portal_search_links,
    fetch_single_url,
    make_job_key,
    scrape_arbeitnow,
    scrape_ashby_board,
    scrape_greenhouse_board,
    scrape_indian_portals_search,
    scrape_keka_board,
    scrape_lever_board,
    scrape_recruitee_board,
    scrape_remoteok,
    scrape_smartrecruiters_board,
    scrape_workable_board,
    scrape_zohorecruit_board,
)
from app.services.llm_provider import LLMError, resolve_user_llm_config
from app.services.posting_guard import sanitize_text

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


DEFAULT_INDIA_TERMS = {
    "india",
    "noida",
    "gurugram",
    "gurgaon",
    "delhi",
    "ncr",
    "mohali",
    "chandigarh",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "mumbai",
    "navi mumbai",
    "pune",
    "chennai",
    "kolkata",
    "ahmedabad",
}

FOREIGN_ONLY_MARKERS = (
    "us only",
    "usa only",
    "united states",
    "u.s.",
    "us remote",
    "uk only",
    "united kingdom",
    "london",
    "europe only",
    "eu only",
    "germany",
    "berlin",
    "canada",
    "latam",
    "philippines",
    "singapore",
    "dubai",
    "australia",
)


def _matches_india_filter(item: FetchedJob, extra_terms: list[str]) -> bool:
    """Keep jobs located in India/preferred cities or India-eligible remote roles."""
    loc = (item.location or "").lower()
    title = (item.title or "").lower()
    hay = f"{loc} {title}"

    india_terms = set(DEFAULT_INDIA_TERMS) | {t.lower().strip() for t in extra_terms if t.strip()}
    if any(term in hay for term in india_terms):
        return True
    if any(marker in hay for marker in FOREIGN_ONLY_MARKERS):
        return False
    # Plain "Remote" or "Anywhere" without foreign restriction stays eligible
    return "remote" in loc or "anywhere" in loc


_SENIOR_TITLE_RE = re.compile(
    r"\b(?:senior|sr\.?|staff|principal|lead|manager|director|vp|vice\s+president|"
    r"head\s+of|architect|distinguished|fellow|sde[- ]?(?:3|iii|4|iv)|l[5-9])\b",
    re.IGNORECASE,
)

_EXP_REQ_PATTERNS = [
    re.compile(
        r"(?:minimum|at\s+least|min\.?|requires?|required|requiring|must\s+have)\s+"
        r"(\d{1,2})\s*(?:\+|to|-|–)?\s*(?:\d{1,2})?\s*\+?\s*(?:years?|yrs?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(\d{1,2})\s*\+\s*(?:years?|yrs?)\s+(?:of\s+)?(?:\w+\s+){0,3}"
        r"(?:experience|exp|software|development|engineering|coding|programming|python|backend|industry|work|role)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(\d{1,2})\s*(?:-|–|to)\s*\d{1,2}\s*(?:years?|yrs?)\s+(?:of\s+)?(?:\w+\s+){0,3}"
        r"(?:experience|exp|software|development|engineering|relevant|work)\b",
        re.IGNORECASE,
    ),
]


def _extract_required_min_years(text: str) -> list[int]:
    """Extract stated minimum years-of-experience thresholds from posting text."""
    mins: list[int] = []
    for pat in _EXP_REQ_PATTERNS:
        for match in pat.finditer(text or ""):
            val = int(match.group(1))
            if 1 <= val <= 25:
                mins.append(val)
    return mins


def _matches_experience_filter(
    title: str,
    description: str,
    max_years: int | None,
    skip_senior_titles: bool = True,
) -> bool:
    """Keep entry/junior/mid roles matching max_years and filter out senior/10+ yr roles."""
    if skip_senior_titles and _SENIOR_TITLE_RE.search(title or ""):
        return False
    if max_years is None:
        return True
    mins = _extract_required_min_years(f"{title}\n{description}")
    return not any(y > max_years for y in mins)


_GENERIC_ROLE_WORDS = {
    "developer",
    "engineer",
    "programmer",
    "specialist",
    "analyst",
    "associate",
    "junior",
    "jr",
    "senior",
    "sr",
    "lead",
    "intern",
    "trainee",
    "entry",
    "level",
    "i",
    "ii",
    "iii",
    "1",
    "2",
}

_SPECIALTY_EXCLUSION_TOKENS = [
    "sales",
    "marketing",
    "recruiter",
    "human resources",
    "accountant",
    "finance",
    "legal",
    "frontend",
    "ui/ux",
    "designer",
    "ios",
    "android",
    "flutter",
    "react native",
    "salesforce",
    "sap",
    "qa",
    "sdet",
    "quality assurance",
    "devops",
    "sre",
    "site reliability",
    "ci/cd",
    "cicd",
    "ci cd",
    "infrastructure",
    "platform engineer",
    "release engineer",
    "build engineer",
    "cloud engineer",
    "kubernetes",
    "terraform",
    "sysadmin",
    "embedded",
    "firmware",
    "blockchain",
    "golang",
    "java developer",
    "c++",
    ".net",
    "customer support",
]


def _matches_title_relevance(title: str, target_roles: list[str]) -> bool:
    """Match job title against candidate's target_roles while excluding unrelated specialties."""
    roles = [r.strip().lower() for r in (target_roles or []) if r.strip()]
    if not roles:
        return True

    title_raw = (title or "").lower()
    title_clean = re.sub(r"[^a-z0-9]+", " ", title_raw).strip()
    roles_joined = " ".join(roles)

    for excl in _SPECIALTY_EXCLUSION_TOKENS:
        if excl not in roles_joined and re.search(rf"\b{re.escape(excl)}\b", title_raw):
            return False

    for role in roles:
        role_clean = re.sub(r"[^a-z0-9]+", " ", role).strip()
        if role_clean and role_clean in title_clean:
            return True

    domain_tokens: set[str] = set()
    for role in roles:
        for tok in re.split(r"[^a-z0-9]+", role):
            if len(tok) >= 2 and tok not in _GENERIC_ROLE_WORDS:
                domain_tokens.add(tok)

    if "software" in domain_tokens:
        if re.search(r"\b(?:software\s+(?:engineer|developer|development)|sde)\b", title_clean):
            return True
    if domain_tokens & {"ai", "ml", "llm", "genai", "generative", "rag", "nlp", "intelligence", "learning"}:
        if re.search(
            r"\b(?:ai|ml|genai|gen\s*ai|llm|rag|nlp|machine\s+learning|deep\s+learning|generative\s+ai|data\s+scientist)\b",
            title_clean,
        ):
            return True
    if domain_tokens & {"python", "django", "fastapi", "flask", "backend"}:
        if re.search(r"\b(?:python|django|fastapi|flask|backend|back\s*end)\b", title_clean):
            return True

    custom_tokens = domain_tokens - {"software", "ai", "ml", "llm", "genai", "generative", "rag", "nlp", "python", "django", "fastapi", "flask", "backend"}
    for tok in custom_tokens:
        if re.search(rf"\b{re.escape(tok)}\b", title_clean):
            return True

    return False


def _matches_date_filter(posted_date: str | None, max_age_days: int | None) -> bool:
    """Reject dated postings older than max_age_days (keeps unknown-date ATS postings)."""
    if max_age_days is None or not posted_date:
        return True
    try:
        posted_dt = date.fromisoformat(str(posted_date).strip()[:10])
    except ValueError:
        return True
    age = (datetime.now(timezone.utc).date() - posted_dt).days
    return age <= max_age_days


_PRIORITY_SKILL_RULES: list[tuple[str, re.Pattern[str], int, str]] = [
    ("Python", re.compile(r"\bpython\b", re.I), 20, "core"),
    ("AI/ML", re.compile(r"\b(?:ai|ml|ai/ml|machine\s+learning|deep\s+learning|artificial\s+intelligence)\b", re.I), 15, "core"),
    ("GenAI/LLM/RAG", re.compile(r"\b(?:genai|gen\s*ai|generative\s+ai|llms?|rag|langchain|embeddings?)\b", re.I), 15, "core"),
    ("FastAPI/Django", re.compile(r"\b(?:fastapi|django|flask|drf)\b", re.I), 15, "core"),
    ("Backend", re.compile(r"\b(?:backend|back-end|rest\s*api|restful)\b", re.I), 10, "core"),
    ("Software Dev", re.compile(r"\b(?:software\s+(?:developer|engineer|development)|sde)\b", re.I), 8, "core"),
    ("PostgreSQL", re.compile(r"\b(?:postgres|postgresql)\b", re.I), 10, "db"),
    ("SQL", re.compile(r"\bsql\b", re.I), 8, "db"),
    ("MongoDB", re.compile(r"\b(?:mongodb|mongo)\b", re.I), 10, "db"),
]

_DEVOPS_SIGNAL_RE = re.compile(
    r"\b(?:ci/cd|cicd|jenkins|terraform|ansible|helm|argocd|devops|site\s+reliability|kubernetes|k8s)\b",
    re.I,
)
_CORE_STACK_LABELS = {"Python", "AI/ML", "GenAI/LLM/RAG", "FastAPI/Django"}


def _compute_skill_priority(
    title: str,
    description: str,
    profile: CandidateProfile | None = None,
) -> tuple[list[str], int]:
    """Extract matched skills and compute a normalized 0-100 Skill Match score.

    Breakdown (out of 100):
    - Core Python / AI-ML / Backend stack: up to 50 pts
    - Database stack (SQL / PostgreSQL / MongoDB + combo bonus): up to 25 pts
    - Title keyword alignment: up to 15 pts
    - Extra custom skills from candidate profile: up to 10 pts
    """
    title_text = title or ""
    full_text = f"{title_text}\n{description or ''}"
    matched: list[str] = []
    core_pts = 0
    db_pts = 0
    title_pts = 0

    for label, pat, weight, bucket in _PRIORITY_SKILL_RULES:
        if pat.search(full_text):
            matched.append(label)
            if bucket == "core":
                core_pts += weight
            else:
                db_pts += weight
            if pat.search(title_text):
                title_pts += 8 if label in (_CORE_STACK_LABELS | {"Backend"}) else 7

    # Include custom profile skills if not already covered
    custom_pts = 0
    if profile and isinstance(profile.skills, dict):
        seen_low = {m.lower() for m in matched}
        for cat in profile.skills.get("categories", []):
            for sk in (cat.get("items") or []):
                s_clean = str(sk).strip()
                if len(s_clean) >= 2 and s_clean.lower() not in seen_low:
                    if re.search(rf"\b{re.escape(s_clean)}\b", full_text, re.I):
                        matched.append(s_clean)
                        seen_low.add(s_clean.lower())
                        custom_pts += 3

    has_db = any(db in matched for db in ("SQL", "PostgreSQL", "MongoDB"))
    has_core = any(c in matched for c in _CORE_STACK_LABELS)
    if has_core and has_db:
        db_pts += 5

    total_score = min(
        100,
        min(50, core_pts) + min(25, db_pts) + min(15, title_pts) + min(10, custom_pts),
    )
    return matched[:12], total_score


def _matches_priority_stack(
    title: str,
    description: str,
    profile: CandidateProfile | None = None,
) -> bool:
    """Require core Python/AI/Backend stack and block CI/CD or DevOps-dominated jobs."""
    matched, _ = _compute_skill_priority(title, description, profile)
    has_core = any(m in _CORE_STACK_LABELS or m == "Backend" for m in matched)
    if not has_core:
        return False

    title_low = (title or "").lower()
    if _DEVOPS_SIGNAL_RE.search(title_low):
        return False

    devops_hits = len(_DEVOPS_SIGNAL_RE.findall(description or ""))
    has_title_core = any(
        re.search(r"\b(?:python|ai|ml|llm|rag|genai|django|fastapi|backend)\b", title_low)
        for _ in [0]
    )
    if devops_hits >= 3 and not has_title_core and "Python" not in matched:
        return False
    return True


def _serialize_job_out(row: JobPosting, profile: CandidateProfile | None) -> JobOut:
    """Attach computed skill tags and priority score onto JobOut without DB schema changes."""
    matched, prio = _compute_skill_priority(row.title, row.cleaned_description, profile)
    out = JobOut.model_validate(row)
    out.matched_skills = matched
    out.priority_score = prio
    return out


def _upsert_fetched_jobs(user_id: str, fetched: list[FetchedJob], db: Session) -> list[JobPosting]:
    existing_keys = set(db.scalars(select(JobPosting.job_key).where(JobPosting.user_id == user_id)).all())
    existing_urls = {
        u for u in db.scalars(select(JobPosting.url).where(JobPosting.user_id == user_id)).all() if u
    }
    added: list[JobPosting] = []
    for item in fetched:
        if item.job_key in existing_keys or (item.url and item.url in existing_urls):
            continue
        row = JobPosting(
            user_id=user_id,
            job_key=item.job_key,
            title=item.title[:500],
            company=item.company[:255],
            location=item.location[:255],
            url=item.url[:1000],
            source=item.source,
            portal=item.portal,
            employment_type=item.employment_type,
            posted_date=item.posted_date,
            deadline=item.deadline,
            raw_description=item.raw_description,
            cleaned_description=item.cleaned_description,
            guard_verdict=item.guard_verdict[:255],
            guard_findings=item.guard_findings,
            status="new",
        )
        db.add(row)
        existing_keys.add(item.job_key)
        if item.url:
            existing_urls.add(item.url)
        added.append(row)
    db.commit()
    for row in added:
        db.refresh(row)
    return added


@router.get("/portal-links")
def get_portal_links(
    max_age_days: int = 10,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return pre-filtered search URLs for the 9 Indian job portals tailored to candidate roles/cities."""
    profile = get_or_create_profile(current_user, db)
    links = build_indian_portal_search_links(profile.target_roles, profile.preferred_locations, max_age_days)
    return {
        "links": links,
        "server_search_configured": bool(
            settings.SEARCH_PROVIDER in {"tavily", "serper"} and settings.SEARCH_API_KEY
        ),
        "server_search_provider": settings.SEARCH_PROVIDER,
    }


@router.get("", response_model=list[JobOut])
def list_jobs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List jobs ordered so Python/AI/Backend + DB skill matches and higher fit scores float to top."""
    profile = get_or_create_profile(current_user, db)
    stmt = select(JobPosting).where(JobPosting.user_id == current_user.id)
    rows = list(db.scalars(stmt).all())
    outs = [_serialize_job_out(r, profile) for r in rows]
    outs.sort(
        key=lambda j: (
            0 if "Excluded" in (j.rank_verdict or "") else 1,
            j.priority_score,
            j.rank_score if j.rank_score is not None else -1,
            j.posted_date or "",
            j.created_at.timestamp() if j.created_at else 0,
        ),
        reverse=True,
    )
    return outs


@router.post("/scrape")
async def scrape_jobs(
    payload: ScrapeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Scrape free public ATS boards (Greenhouse/Lever/Ashby) and public feeds (RemoteOK/Arbeitnow)."""
    profile = get_or_create_profile(current_user, db)
    sources = payload.ats_sources or profile.ats_sources or []

    keywords: list[str] = []
    for role in profile.target_roles or []:
        keywords.extend(role.split()[:2])
    if isinstance(profile.skills, dict):
        for cat in profile.skills.get("categories", []):
            keywords.extend((cat.get("items") or [])[:4])
    keywords = list(dict.fromkeys(k.strip(",/") for k in keywords if len(k.strip()) >= 2))[:12]

    tasks = []
    if payload.include_ats_boards:
        for src in sources:
            enabled = src.get("enabled", True) if isinstance(src, dict) else getattr(src, "enabled", True)
            if not enabled:
                continue
            prov = src.get("provider") if isinstance(src, dict) else src.provider
            slug = src.get("slug") if isinstance(src, dict) else src.slug
            cname = (src.get("company_name") if isinstance(src, dict) else src.company_name) or ""
            if prov == "greenhouse":
                tasks.append(scrape_greenhouse_board(slug, cname, payload.limit_per_source))
            elif prov == "lever":
                tasks.append(scrape_lever_board(slug, cname, payload.limit_per_source))
            elif prov == "ashby":
                tasks.append(scrape_ashby_board(slug, cname, payload.limit_per_source))
            elif prov == "zohorecruit":
                tasks.append(scrape_zohorecruit_board(slug, cname, payload.limit_per_source))
            elif prov == "keka":
                tasks.append(scrape_keka_board(slug, cname, payload.limit_per_source))
            elif prov == "smartrecruiters":
                tasks.append(scrape_smartrecruiters_board(slug, cname, payload.limit_per_source))
            elif prov == "workable":
                tasks.append(scrape_workable_board(slug, cname, payload.limit_per_source))
            elif prov == "recruitee":
                tasks.append(scrape_recruitee_board(slug, cname, payload.limit_per_source))

    search_prov = (payload.search_provider or settings.SEARCH_PROVIDER or "").strip().lower()
    search_key = (payload.search_api_key or settings.SEARCH_API_KEY or "").strip()
    if payload.include_portals_search and search_prov in {"tavily", "serper"} and search_key:
        tasks.append(
            scrape_indian_portals_search(
                search_prov,
                search_key,
                profile.target_roles,
                keywords,
                profile.preferred_locations,
                payload.max_age_days or 10,
                limit=30,
            )
        )

    if payload.include_remoteok:
        tasks.append(scrape_remoteok(keywords or ["python", "ai"], payload.limit_per_source))
    if payload.include_arbeitnow:
        tasks.append(scrape_arbeitnow(keywords or ["python", "ai"], payload.limit_per_source))

    batches = await asyncio.gather(*tasks, return_exceptions=True)
    fetched: list[FetchedJob] = []
    errors: list[str] = []
    for res in batches:
        if isinstance(res, Exception):
            errors.append(str(res))
        else:
            fetched.extend(res)

    skipped_foreign = 0
    if payload.india_only:
        loc_terms = list(profile.preferred_locations or []) + list(payload.location_keywords or [])
        filtered = [j for j in fetched if _matches_india_filter(j, loc_terms)]
        skipped_foreign = len(fetched) - len(filtered)
        fetched = filtered

    skipped_senior = 0
    if payload.max_experience_years is not None or payload.skip_senior_titles:
        exp_filtered = [
            j
            for j in fetched
            if _matches_experience_filter(
                j.title,
                j.cleaned_description,
                payload.max_experience_years,
                payload.skip_senior_titles,
            )
        ]
        skipped_senior = len(fetched) - len(exp_filtered)
        fetched = exp_filtered

    skipped_irrelevant = 0
    if payload.match_target_roles and profile.target_roles:
        title_filtered = [j for j in fetched if _matches_title_relevance(j.title, profile.target_roles)]
        skipped_irrelevant = len(fetched) - len(title_filtered)
        fetched = title_filtered

    skipped_old = 0
    if payload.max_age_days is not None:
        date_filtered = [j for j in fetched if _matches_date_filter(j.posted_date, payload.max_age_days)]
        skipped_old = len(fetched) - len(date_filtered)
        fetched = date_filtered

    skipped_stack = 0
    if payload.require_priority_stack:
        stack_filtered = [
            j for j in fetched if _matches_priority_stack(j.title, j.cleaned_description, profile)
        ]
        skipped_stack = len(fetched) - len(stack_filtered)
        fetched = stack_filtered

    # Prioritize Python / AI-ML / Backend + SQL / Postgres / MongoDB matches to the top before upsert
    fetched.sort(
        key=lambda j: (
            _compute_skill_priority(j.title, j.cleaned_description, profile)[1],
            j.posted_date or "",
        ),
        reverse=True,
    )

    added = _upsert_fetched_jobs(current_user.id, fetched, db)
    added_outs = [_serialize_job_out(r, profile) for r in added]
    added_outs.sort(key=lambda x: x.priority_score, reverse=True)
    return {
        "fetched_total": len(fetched) + skipped_foreign + skipped_senior + skipped_irrelevant + skipped_old + skipped_stack,
        "skipped_foreign": skipped_foreign,
        "skipped_senior": skipped_senior,
        "skipped_irrelevant": skipped_irrelevant + skipped_stack,
        "skipped_old": skipped_old,
        "added_count": len(added),
        "skipped_duplicates": max(0, len(fetched) - len(added)),
        "added": added_outs,
        "errors": errors,
    }


@router.post("/import", response_model=JobOut)
async def import_job(
    payload: ImportJobRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Import a job posting from a direct URL (with robots.txt + guard) or pasted text."""
    if payload.raw_text.strip():
        guard = sanitize_text(payload.raw_text)
        if not guard.cleaned_text:
            raise HTTPException(status_code=400, detail=guard.verdict)
        title = payload.title.strip() or "Pasted Job Posting"
        company = payload.company.strip() or "Unknown Company"
        item = FetchedJob(
            job_key=make_job_key(company, title, payload.url),
            title=title,
            company=company,
            location=payload.location.strip(),
            url=payload.url.strip(),
            source="pasted_text",
            portal="manual",
            employment_type=None,
            posted_date=None,
            deadline=None,
            raw_description=payload.raw_text[:50000],
            cleaned_description=guard.cleaned_text[:30000],
            guard_verdict=guard.verdict,
            guard_findings=guard.findings,
        )
    elif payload.url.strip():
        try:
            item = await fetch_single_url(
                payload.url.strip(),
                title_hint=payload.title.strip(),
                company_hint=payload.company.strip(),
                location_hint=payload.location.strip(),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        raise HTTPException(status_code=400, detail="Provide either a job URL or pasted job text.")

    added = _upsert_fetched_jobs(current_user.id, [item], db)
    if added:
        return added[0]
    existing = db.scalar(
        select(JobPosting).where(JobPosting.user_id == current_user.id, JobPosting.job_key == item.job_key)
    )
    if existing:
        return existing
    raise HTTPException(status_code=409, detail="Job already exists in your list.")


@router.post("/rank")
async def rank_jobs(
    payload: RankRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Batch-score jobs against the user's profile using Gates + weighted rubric."""
    profile = get_or_create_profile(current_user, db)
    cfg = resolve_user_llm_config(current_user)

    stmt = select(JobPosting).where(JobPosting.user_id == current_user.id)
    if payload.job_ids:
        stmt = stmt.where(JobPosting.id.in_(payload.job_ids))
    elif not payload.rerank_all:
        stmt = stmt.where(JobPosting.status == "new")

    pool = list(db.scalars(stmt.order_by(JobPosting.created_at.desc()).limit(100)).all())
    if not pool:
        return {"ranked_count": 0, "jobs": [], "errors": []}

    # Prioritize entry/early-mid roles matching target_roles before senior/heavy-experience postings
    role_tokens = {
        tok.lower()
        for role in (profile.target_roles or [])
        for tok in role.split()
        if len(tok.strip()) >= 2
    } or {"python", "backend", "django", "fastapi", "ai", "ml"}

    def _priority_key(j: JobPosting) -> tuple[int, int, int]:
        is_entry_mid = 0 if _matches_experience_filter(j.title, j.cleaned_description, 3, True) else 1
        _, skill_score = _compute_skill_priority(j.title, j.cleaned_description, profile)
        title_low = (j.title or "").lower()
        role_match = 0 if any(tok in title_low for tok in role_tokens) else 1
        return (is_entry_mid, role_match, -skill_score)

    if not payload.job_ids:
        pool.sort(key=_priority_key)
    candidates = pool[: payload.limit]

    ranked_rows: list[JobPosting] = []
    errors: list[str] = []
    for job in candidates:
        try:
            result = await evaluate_job_fit(profile, job, cfg, deep=False)
            job.rank_score = result["overall_score"]
            job.rank_verdict = result["verdict"]
            job.dimension_scores = result["scores"]
            job.eligibility_gate = result["eligibility_gate"]
            job.eligibility_note = result["eligibility_note"]
            job.language_gate = result["language_gate"]
            job.language_note = result["language_note"]
            job.location_verdict = result["location_verdict"]
            job.strengths = result["strengths"]
            job.gaps = result["gaps"]
            job.status = "ranked"
            job.ranked_at = datetime.now(timezone.utc)
            db.add(job)
            ranked_rows.append(job)
        except LLMError as exc:
            errors.append(f"{job.title}: {exc}")
            break
        except Exception as exc:
            errors.append(f"{job.title}: {exc}")

    db.commit()
    for r in ranked_rows:
        db.refresh(r)

    ranked_rows.sort(key=lambda x: x.rank_score or 0, reverse=True)
    return {
        "ranked_count": len(ranked_rows),
        "jobs": [JobOut.model_validate(r) for r in ranked_rows],
        "errors": errors,
    }


@router.delete("/cleanup-excluded")
def cleanup_excluded_jobs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove all jobs marked Excluded (Gate FAIL) for the current user."""
    excluded = list(
        db.scalars(
            select(JobPosting).where(
                JobPosting.user_id == current_user.id,
                JobPosting.rank_verdict == "Excluded (Gate FAIL)",
            )
        ).all()
    )
    for row in excluded:
        db.delete(row)
    db.commit()
    return {"deleted_count": len(excluded)}


@router.delete("/cleanup-senior")
def cleanup_senior_jobs(
    max_years: int = 3,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove unapplied senior/high-experience jobs exceeding max_years (or senior/staff titles)."""
    rows = list(
        db.scalars(
            select(JobPosting).where(
                JobPosting.user_id == current_user.id,
                JobPosting.status.in_(["new", "ranked"]),
            )
        ).all()
    )
    deleted = 0
    for row in rows:
        if not _matches_experience_filter(row.title, row.cleaned_description, max_years, True):
            db.delete(row)
            deleted += 1
    db.commit()
    return {"deleted_count": deleted}


@router.delete("/cleanup-stale")
def cleanup_stale_or_irrelevant_jobs(
    max_age_days: int = 10,
    match_target_roles: bool = True,
    require_priority_stack: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove unapplied/undrafted jobs older than max_age_days, off-title, or CI/CD/DevOps dominated."""
    from app.models.application import Application

    profile = get_or_create_profile(current_user, db)
    drafted_job_ids = set(
        db.scalars(select(Application.job_id).where(Application.user_id == current_user.id)).all()
    )
    rows = list(
        db.scalars(
            select(JobPosting).where(
                JobPosting.user_id == current_user.id,
                JobPosting.status.in_(["new", "ranked"]),
            )
        ).all()
    )
    deleted = 0
    for row in rows:
        if row.id in drafted_job_ids:
            continue
        old_fail = not _matches_date_filter(row.posted_date, max_age_days)
        title_fail = (
            match_target_roles
            and bool(profile.target_roles)
            and not _matches_title_relevance(row.title, profile.target_roles)
        )
        stack_fail = require_priority_stack and not _matches_priority_stack(
            row.title, row.cleaned_description, profile
        )
        if old_fail or title_fail or stack_fail:
            db.delete(row)
            deleted += 1
    db.commit()
    return {"deleted_count": deleted}


@router.delete("/{job_id}")
def delete_job(job_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete a job posting owned by the current user."""
    job = db.scalar(select(JobPosting).where(JobPosting.id == job_id, JobPosting.user_id == current_user.id))
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    db.delete(job)
    db.commit()
    return {"deleted": True}
