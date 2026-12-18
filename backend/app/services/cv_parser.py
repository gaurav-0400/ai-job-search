import io
from pypdf import PdfReader

from app.schemas.common import ProfilePayload
from app.services.llm_provider import LLMConfig, call_llm_json


def extract_pdf_text_and_links(pdf_bytes: bytes) -> tuple[str, list[str]]:
    """Extract readable text and embedded hyperlink URIs from an uploaded CV PDF."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages_text: list[str] = []
    uris: list[str] = []

    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages_text.append(text.strip())
        annots = page.get("/Annots") or []
        for annot in annots:
            try:
                obj = annot.get_object()
                action = obj.get("/A")
                if action and "/URI" in action:
                    uri = str(action["/URI"]).strip()
                    if uri and uri not in uris:
                        uris.append(uri)
            except Exception:
                continue

    return "\n\n".join(pages_text), uris


CV_EXTRACT_SYSTEM = """You are a precise resume parser. Extract ONLY facts explicitly present in the provided CV text and extracted links.
STRICT RULES:
- NEVER invent, assume, or extrapolate any date, company, title, degree, metric, spoken language, or skill not stated in the CV.
- For "target_roles", derive 3-6 realistic job titles the candidate qualifies for based strictly on the skills, experience, and projects in the CV (e.g., "Python Developer", "Backend Developer", "FastAPI Developer", "AI Engineer").
- If spoken_languages or work_authorization are not mentioned in the CV, leave them empty ([] or "").
- Return ONLY valid JSON matching the exact requested keys."""


async def parse_cv_to_profile(raw_text: str, extracted_links: list[str], config: LLMConfig) -> dict:
    """Use configured LLM to structure extracted CV text into ProfilePayload fields."""
    links_str = "\n".join(f"- {u}" for u in extracted_links[:30]) or "(none)"
    user_prompt = f"""Parse the CV below into this exact JSON schema:
{{
  "full_name": "string",
  "headline": "string",
  "summary": "string",
  "location": "string",
  "phone": "string",
  "email": "string",
  "linkedin_url": "string",
  "github_url": "string",
  "employment_status": "string",
  "work_authorization": "string",
  "target_roles": ["3-6 suitable job titles grounded strictly in CV skills & experience"],
  "spoken_languages": [{{"language": "string", "level": "string", "notes": ""}}],
  "education": [{{"degree": "string", "period": "string", "institution": "string", "details": "string"}}],
  "experience": [{{"title": "string", "company": "string", "period": "string", "location": "string", "bullets": ["string"]}}],
  "projects": [{{"name": "string", "tech_stack": "string", "github_url": "string", "live_url": "string", "bullets": ["string"]}}],
  "skills": {{"categories": [{{"name": "string", "items": ["string"]}}]}},
  "certifications": ["string"]
}}

Extracted embedded PDF hyperlinks (match project/LinkedIn/GitHub URLs only if corresponding item is on CV):
{links_str}

CV Text:
{raw_text[:18000]}"""

    data = await call_llm_json(CV_EXTRACT_SYSTEM, user_prompt, config, temperature=0.0, max_tokens=3000)
    # Validate / normalize through Pydantic while preserving only extracted fields
    normalized = ProfilePayload(
        full_name=data.get("full_name", "") or "",
        headline=data.get("headline", "") or "",
        summary=data.get("summary", "") or "",
        location=data.get("location", "") or "",
        phone=data.get("phone", "") or "",
        email=data.get("email", "") or "",
        linkedin_url=data.get("linkedin_url", "") or "",
        github_url=data.get("github_url", "") or "",
        employment_status=data.get("employment_status", "") or "",
        work_authorization=data.get("work_authorization", "") or "",
        target_roles=[str(r).strip() for r in (data.get("target_roles") or []) if str(r).strip()],
        spoken_languages=data.get("spoken_languages") or [],
        education=data.get("education") or [],
        experience=data.get("experience") or [],
        projects=data.get("projects") or [],
        skills=data.get("skills") or {},
        certifications=data.get("certifications") or [],
    )
    return normalized.model_dump()
