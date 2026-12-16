import json
from typing import Any

from app.models.job import JobPosting
from app.models.profile import CandidateProfile
from app.services.evaluator import compact_profile_summary
from app.services.llm_provider import LLMConfig, call_llm_json


PREP_SYSTEM = """You are an interview coach preparing a candidate for a real interview.
CRITICAL RULES:
- Ground every STAR story and technical talking point ONLY in the Candidate Profile JSON.
- Never fabricate metrics or experience.
- For genuine gaps between the profile and job posting, write honest "bridge" answers (acknowledge the gap, point to adjacent hands-on experience, show readiness to learn).
Return ONLY valid JSON."""


async def generate_interview_prep(
    profile: CandidateProfile,
    job: JobPosting,
    stage: str,
    config: LLMConfig,
) -> dict[str, Any]:
    """Generate stage-specific interview prep pack grounded in candidate profile."""
    prof_json = json.dumps(compact_profile_summary(profile), ensure_ascii=False)
    prompt = f"""Generate an interview prep pack for stage "{stage}" for {job.title} at {job.company}.
Return JSON:
{{
  "stage": "{stage}",
  "elevator_pitch": "30-45 second self-intro tailored to this company",
  "star_stories": [
    {{
      "title": "string",
      "situation": "string",
      "task": "string",
      "action": "string",
      "result": "string",
      "best_for": "question types"
    }}
  ],
  "likely_technical_questions": [{{"question": "string", "talking_points": ["string"]}}],
  "gap_bridge_answers": [{{"gap": "string", "honest_bridge": "string"}}],
  "questions_to_ask_interviewer": ["4-5 smart role/team questions"]
}}

Candidate Profile:
{prof_json}

Job Posting:
{job.cleaned_description[:10000]}"""

    return await call_llm_json(PREP_SYSTEM, prompt, config, temperature=0.2, max_tokens=2800)
