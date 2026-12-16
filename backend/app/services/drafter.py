import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.models.job import JobPosting
from app.models.profile import CandidateProfile
from app.services.evaluator import compact_profile_summary
from app.services.llm_provider import LLMConfig, call_llm_json


def escape_latex(text: str) -> str:
    """Escape LaTeX special characters safely in body text."""
    if not text:
        return ""
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    out = re.sub(r"\s*\r?\n+\s*", " ", str(text))
    for src, dst in replacements:
        out = out.replace(src, dst)
    return out


def sanitize_ascii_date_range(date_str: str) -> str:
    """Ensure date fields use single ASCII hyphens (prevents Workday/ATS en-dash drops)."""
    if not date_str:
        return ""
    return re.sub(r"\s*[\u2012\u2013\u2014\u2015]+\s*|--+", " - ", date_str).strip()


def sanitize_latex_url(url: str) -> str:
    """Strip tracking query params (like LinkedIn utm_*) and escape TeX-active chars in URLs."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        if parts.query:
            kept = [
                (k, v)
                for k, v in parse_qsl(parts.query, keep_blank_values=True)
                if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "ref"}
            ]
            raw = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))
    except Exception:
        pass
    # Escape %, #, & so hyperref / tabular never splits on URL characters
    for ch, esc in (("%", r"\%"), ("#", r"\#"), ("&", r"\&")):
        raw = raw.replace(ch, esc)
    return raw


def render_moderncv_latex(profile: CandidateProfile, tailored: dict[str, Any]) -> str:
    """Render tailored CV sections into stock moderncv banking LaTeX template."""
    full_name = (profile.full_name or "Candidate").strip()
    parts = full_name.split()
    first_name = escape_latex(parts[0]) if parts else "Candidate"
    last_name = escape_latex(" ".join(parts[1:])) if len(parts) > 1 else ""

    address_line = f"\\address{{{escape_latex(profile.location)}}}{{}}{{}}\n" if profile.location else ""
    phone_line = f"\\phone[mobile]{{{escape_latex(profile.phone)}}}\n" if profile.phone else ""
    email_line = f"\\email{{{escape_latex(profile.email)}}}\n" if profile.email else ""

    links = []
    if profile.linkedin_url:
        u = sanitize_latex_url(profile.linkedin_url)
        if u:
            links.append(f"\\href{{{u}}}{{\\nolinkurl{{{u}}}}}")
    if profile.github_url:
        u = sanitize_latex_url(profile.github_url)
        if u:
            links.append(f"\\href{{{u}}}{{\\nolinkurl{{{u}}}}}")
    extrainfo_line = (
        f"\\extrainfo{{\\urlstyle{{same}}\\begin{{tabular}}[t]{{@{{}}c@{{}}}}"
        + "\\\\".join(links)
        + "\\end{tabular}}\n"
        if links
        else ""
    )

    profile_stmt = escape_latex(tailored.get("profile_statement") or profile.summary or "")

    # Core competencies
    comp_items = []
    raw_comps = tailored.get("core_competencies") if isinstance(tailored, dict) else []
    for item in (raw_comps if isinstance(raw_comps, list) else []):
        if isinstance(item, dict):
            cat = escape_latex(item.get("category", "Skills"))
            vals_raw = item.get("items", "")
            vals = escape_latex(", ".join(vals_raw) if isinstance(vals_raw, list) else str(vals_raw))
        else:
            cat = "Skills"
            vals = escape_latex(str(item))
        if vals:
            comp_items.append(f"\\item \\textbf{{{cat}}}: {vals}")
    if not comp_items and isinstance(profile.skills, dict):
        for cat_obj in profile.skills.get("categories", []):
            cat = escape_latex(cat_obj.get("name", "Skills"))
            vals = escape_latex(", ".join(cat_obj.get("items", [])))
            if vals:
                comp_items.append(f"\\item \\textbf{{{cat}}}: {vals}")
    comp_block = "\n".join(comp_items) or "\\item \\textbf{Technical Skills}: Python"

    # Experience
    exp_blocks = []
    raw_exp = (tailored.get("experience") if isinstance(tailored, dict) else None) or profile.experience or []
    for role in (raw_exp if isinstance(raw_exp, list) else []):
        if not isinstance(role, dict):
            continue
        period = escape_latex(sanitize_ascii_date_range(role.get("period", "")))
        title = escape_latex(role.get("title", ""))
        company = escape_latex(role.get("company", ""))
        loc = escape_latex(role.get("location", ""))
        b_list = role.get("bullets") or []
        if isinstance(b_list, str):
            b_list = [b_list]
        bullets = [
            f"    \\item {{{escape_latex(b)}}}" for b in b_list if str(b).strip()
        ]
        bullets_tex = (
            "\\vspace{1pt}\n\\begin{itemize}\n" + "\n".join(bullets) + "\n\\end{itemize}"
            if bullets
            else ""
        )
        exp_blocks.append(
            f"\\needspace{{5\\baselineskip}}\n\\item{{\\cventry{{{period}}}{{{title}}}{{{company}}}{{{loc}}}{{}}{{{bullets_tex}}}}}"
        )
    exp_section = (
        "\\section{Professional Experience}\n\\vspace{3pt}\n\\begin{itemize}\n"
        + "\n\\vspace{3pt}\n".join(exp_blocks)
        + "\n\\end{itemize}\n"
        if exp_blocks
        else ""
    )

    # Projects
    proj_blocks = []
    raw_proj = (tailored.get("projects") if isinstance(tailored, dict) else None) or profile.projects or []
    for proj in (raw_proj if isinstance(raw_proj, list) else []):
        if not isinstance(proj, dict):
            continue
        name = escape_latex(proj.get("name", ""))
        stack = escape_latex(proj.get("tech_stack", ""))
        p_bullets = proj.get("bullets") or []
        if isinstance(p_bullets, str):
            p_bullets = [p_bullets]
        bullets = [
            f"    \\item {{{escape_latex(b)}}}" for b in p_bullets if str(b).strip()
        ]
        extra_links = []
        if proj.get("github_url"):
            gu = sanitize_latex_url(proj["github_url"])
            if gu:
                extra_links.append(f"\\href{{{gu}}}{{GitHub Repo}}")
        if proj.get("live_url"):
            lu = sanitize_latex_url(proj["live_url"])
            if lu:
                extra_links.append(f"\\href{{{lu}}}{{Live Demo}}")
        if extra_links and bullets:
            bullets[-1] = bullets[-1][:-1] + " (" + ", ".join(extra_links) + ")}"
        bullets_tex = (
            "\\vspace{1pt}\n\\begin{itemize}\n" + "\n".join(bullets) + "\n\\end{itemize}"
            if bullets
            else ""
        )
        proj_blocks.append(
            f"\\needspace{{4\\baselineskip}}\n\\item{{\\cventry{{}}{{{stack}}}{{{name}}}{{}}{{}}{{{bullets_tex}}}}}"
        )
    proj_section = (
        "\\section{Projects}\n\\vspace{3pt}\n\\begin{itemize}\n"
        + "\n\\vspace{3pt}\n".join(proj_blocks)
        + "\n\\end{itemize}\n"
        if proj_blocks
        else ""
    )

    # Education
    edu_blocks = []
    for edu in profile.education or []:
        period = escape_latex(sanitize_ascii_date_range(edu.get("period", "")))
        deg = escape_latex(edu.get("degree", ""))
        inst = escape_latex(edu.get("institution", ""))
        details = escape_latex(edu.get("details", ""))
        details_arg = f"\\vspace{{1pt}}\n{details}" if details else ""
        edu_blocks.append(
            f"\\item{{\\cventry{{{period}}}{{{deg}}}{{{inst}}}{{}}{{}}{{{details_arg}}}}}"
        )
    edu_section = (
        "\\section{Education}\n\\vspace{1pt}\n\\begin{itemize}\n"
        + "\n\\vspace{3pt}\n".join(edu_blocks)
        + "\n\\end{itemize}\n"
        if edu_blocks
        else ""
    )

    # Certifications
    certs = [f"\\item{{{escape_latex(c)}}}" for c in (profile.certifications or []) if str(c).strip()]
    cert_section = (
        "\\section{Certifications}\n\\vspace{1pt}\n\\begin{itemize}\n" + "\n".join(certs) + "\n\\end{itemize}\n"
        if certs
        else ""
    )

    # Languages
    langs = [
        f"{escape_latex(l.get('language', ''))} ({escape_latex(l.get('level', ''))})"
        for l in (profile.spoken_languages or [])
        if isinstance(l, dict) and l.get("language")
    ]
    lang_section = (
        "\\section{Languages}\n\\vspace{1pt}\n\\begin{itemize}\n\\item{"
        + ", ".join(langs)
        + ".}\n\\end{itemize}\n"
        if langs
        else ""
    )

    return rf"""\documentclass[11pt,a4paper,sans]{{moderncv}}
\moderncvstyle{{banking}}
\moderncvcolor{{blue}}

\renewcommand*{{\namefont}}{{\fontsize{{34}}{{36}}\bfseries\upshape}}
\colorlet{{firstnamecolor}}{{color1}}
\colorlet{{lastnamecolor}}{{color1}}
\colorlet{{namecolor}}{{color1}}
\renewcommand*{{\sectionstyle}}[1]{{{{\sectionfont\color{{color1}}#1}}}}
\renewcommand*{{\labelitemi}}{{\strut\textcolor{{color1}}{{\large\rmfamily\textbullet}}}}
\makeatletter
\renewcommand*{{\cventry}}[7][.25em]{{%
  \begin{{tabular*}}{{\linewidth}}{{l@{{\extracolsep{{\fill}}}}r}}%
    \ifboolexpr{{%
      test {{\ifstrempty{{#4}}}}
      and
      test {{\ifstrempty{{#5}}}}}}%
      {{}}%
      {{{{\bfseries #4}} & {{\bfseries #5}}\\}}%
    {{\itshape #3\ifstrempty{{#6}}{{}}{{, #6}}}} & {{\itshape #2}}\\%
  \end{{tabular*}}%
  \ifx&#7&%
  \else{{\\%
    \begin{{minipage}}{{\linewidth}}%
      \small#7%
    \end{{minipage}}}}\fi%
  \par\addvspace{{#1}}}}
\makeatother

\usepackage[utf8]{{inputenc}}
\ifpdftex\usepackage[T1]{{fontenc}}\fi
\AtEndPreamble{{\hypersetup{{
    colorlinks=true,
    linkcolor=blue,
    filecolor=magenta,
    urlcolor=blue,
    pdftitle={{{escape_latex(full_name)} - CV}},
    pdfpagemode=UseNone,
}}}}
\usepackage[scale=0.80]{{geometry}}
\usepackage{{needspace}}

\name{{{first_name}}}{{{last_name}}}
{address_line}{phone_line}{email_line}{extrainfo_line}
\begin{{document}}
\makecvtitle

\vspace{{6pt}}
\small{{{profile_stmt}}}

\section{{Core Competencies}}
\vspace{{1pt}}
\begin{{itemize}}
{comp_block}
\end{{itemize}}

{exp_section}{proj_section}{edu_section}{cert_section}{lang_section}\section{{References}}
\vspace{{1pt}}
\begin{{itemize}}
\item{{Available upon request.}}
\end{{itemize}}

\end{{document}}
"""


def render_cover_letter_latex(profile: CandidateProfile, job: JobPosting, cl_data: dict[str, Any]) -> str:
    """Render tailored cover letter using stock cover.cls with Raleway-Medium bullet wrapper."""
    full_name = escape_latex(profile.full_name or "Candidate")
    contact_parts = []
    if profile.email:
        e = escape_latex(profile.email)
        contact_parts.append(f"\\href{{mailto:{profile.email}}}{{{e}}}")
    if profile.phone:
        contact_parts.append(escape_latex(profile.phone))
    if profile.linkedin_url:
        u = sanitize_latex_url(profile.linkedin_url)
        if u:
            contact_parts.append(f"\\urlstyle{{same}}\\href{{{u}}}{{\\nolinkurl{{{u}}}}}")
    contact_str = " | ".join(contact_parts)

    salutation = escape_latex(cl_data.get("salutation") or "Dear Hiring Manager,") or "Dear Hiring Manager,"
    opening = escape_latex(cl_data.get("opening_paragraph") or "")
    body_intro = escape_latex(cl_data.get("body_intro_paragraph") or "")
    bullets = [f"    \\item {{{escape_latex(b)}}}" for b in (cl_data.get("bullets") or []) if str(b).strip()]
    bullets_block = (
        "{\\raggedright\\fontspec[Path = OpenFonts/fonts/raleway/, BoldFont = Raleway-Bold]{Raleway-Medium}\\fontsize{11pt}{13pt}\\selectfont\n"
        "\\begin{itemize}\n"
        + "\n".join(bullets)
        + "\n\\end{itemize}\\par}\n\\vspace{6pt}\n"
        if bullets
        else ""
    )
    motivation = escape_latex(cl_data.get("company_motivation_paragraph") or "")
    closing_para = escape_latex(cl_data.get("closing_paragraph") or "I look forward to hearing from you.") or "I look forward to hearing from you."

    opening_block = f"\\lettercontent{{{opening}}}\n\n" if opening else ""
    body_intro_block = f"\\lettercontent{{{body_intro}}}\n\n" if body_intro else ""
    motivation_block = f"\\lettercontent{{{motivation}}}\n\n" if motivation else ""

    return rf"""\documentclass[]{{cover}}
\usepackage{{fancyhdr}}

\pagestyle{{fancy}}
\fancyhf{{}}

\rfoot{{Page \thepage \hspace{{0pt}}}}
\thispagestyle{{empty}}
\renewcommand{{\headrulewidth}}{{0pt}}
\begin{{document}}

\namesection{{}}{{\Huge{{{full_name}}}}}{{ {contact_str} }}

\currentdate{{\today}}
\lettercontent{{{salutation}}}

{opening_block}{body_intro_block}{bullets_block}{motivation_block}\lettercontent{{{closing_para}}}

\begin{{flushright}}
\closing{{Kind regards,}}

\signature{{{full_name}}}
\end{{flushright}}
\end{{document}}
"""


DRAFTER_SYSTEM = """You are an expert technical career drafter following strict grounding and echo-trap rules.
CRITICAL RULES:
1. GROUNDING: Every company, title, date, metric, project, and skill MUST come ONLY from the Candidate Profile JSON. NEVER invent experience years, tools, or numbers.
2. ECHO TRAPS: Reuse hard keywords (tools/methods like Python, Django, FastAPI, PostgreSQL, RAG) naturally, but NEVER copy 5+ word phrases or informal voice words from the job posting. Write in the candidate's own natural, professional, first-person active voice.
3. NO EM-DASHES (-- or —) in prose, NO cliches ("passionate about", "hit the ground running", "leverage my skills", "synergies").
4. Keep cover letter concise (230-280 words total across paragraphs + 3-4 bullets) so it fits cleanly on 1 page.
5. Keep CV bullet sets concise and prioritized for relevance so the CV fits cleanly on 2 pages.
Return ONLY valid JSON."""


REVIEWER_SYSTEM = """You are an independent Hiring-Manager Reviewer auditing a drafted CV and Cover Letter.
Check two things against the Candidate Profile JSON and Job Posting:
1. FACTUAL GROUNDING AUDIT: Did the draft invent or exaggerate any date, title, employer, metric, or skill not present in the Candidate Profile? If yes, list exact fixes.
2. ECHO-TRAP CHECK: Did the draft copy 5+ word clauses or voice words from the job posting? If yes, flag them with natural rewrites while preserving hard keywords.
3. QUALITY & TONE: Flag any em-dashes, cliches, or unaddressed gaps.
Return ONLY valid JSON."""


def _compact_draft_profile(profile: CandidateProfile, low_tpm: bool) -> dict[str, Any]:
    """Keep all factual CV/project/skill fields while trimming boilerplate for low-TPM tiers."""
    prof = compact_profile_summary(profile)
    if not low_tpm:
        return prof
    return {
        "full_name": prof.get("full_name"),
        "headline": prof.get("headline"),
        "summary": (prof.get("summary") or "")[:500],
        "work_authorization": prof.get("work_authorization"),
        "spoken_languages": prof.get("spoken_languages"),
        "education": prof.get("education"),
        "experience": [
            {
                "title": e.get("title"),
                "company": e.get("company"),
                "period": e.get("period"),
                "location": e.get("location"),
                "bullets": (e.get("bullets") or [])[:4],
            }
            for e in (prof.get("experience") or [])
        ],
        "projects": [
            {
                "name": p.get("name"),
                "tech_stack": p.get("tech_stack"),
                "github_url": p.get("github_url"),
                "live_url": p.get("live_url"),
                "bullets": (p.get("bullets") or [])[:3],
            }
            for p in (prof.get("projects") or [])
        ],
        "skills": prof.get("skills"),
        "certifications": prof.get("certifications"),
    }


async def draft_and_review_application(
    profile: CandidateProfile,
    job: JobPosting,
    config: LLMConfig,
    *,
    include_form_answers: bool = True,
) -> dict[str, Any]:
    """Run Drafter -> Reviewer -> Revision pipeline and produce LaTeX + form answers."""
    low_tpm = config.provider == "groq"
    prof_json = json.dumps(_compact_draft_profile(profile, low_tpm), ensure_ascii=False)
    desc_limit_1 = 3200 if low_tpm else 10000
    draft_max_toks = 2600 if low_tpm else 3400
    desc_limit_2 = 2000 if low_tpm else 7000
    draft_slice_2 = 4500 if low_tpm else 11000
    review_max_toks = 1400 if low_tpm else 2000

    form_schema = (
        """,
  "form_answers": {
    "self_introduction": "100-140 word single-paragraph intro grounded in profile",
    "why_this_company": "70-110 word motivation answer",
    "key_project_summary": "70-110 word summary of most relevant project"
  }"""
        if include_form_answers
        else ""
    )

    draft_prompt = f"""Draft a tailored CV payload, Cover Letter payload{", and short portal form answers" if include_form_answers else ""} for this role.
Return JSON:
{{
  "cv": {{
    "profile_statement": "3-4 sentence tailored elevator pitch grounded in profile",
    "core_competencies": [{{"category": "string", "items": "comma-separated skills"}}],
    "experience": [{{"title": "string", "company": "string", "period": "string", "location": "string", "bullets": ["string"]}}],
    "projects": [{{"name": "string", "tech_stack": "string", "github_url": "string", "live_url": "string", "bullets": ["string"]}}]
  }},
  "cover_letter": {{
    "salutation": "Dear Hiring Manager,",
    "opening_paragraph": "2-3 sentences connecting role and strongest relevant background",
    "body_intro_paragraph": "1-2 sentences introducing how you solve their core tasks",
    "bullets": ["3-4 specific, grounded outcome/project bullets"],
    "company_motivation_paragraph": "2-3 sentences on why this company/role and honest bridging of any gaps",
    "closing_paragraph": "1-2 concise forward-looking sentences"
  }}{form_schema}
}}

Candidate Profile (SOLE SOURCE OF TRUTH):
{prof_json}

Target Job ({job.title} at {job.company}, {job.location}):
{job.cleaned_description[:desc_limit_1]}"""

    draft = await call_llm_json(DRAFTER_SYSTEM, draft_prompt, config, temperature=0.2, max_tokens=draft_max_toks)

    # Pass 2: Independent Reviewer audit
    review_prompt = f"""Audit this draft against the Candidate Profile (truth) and Job Posting (echo traps).
Return JSON:
{{
  "grounding_issues": ["string (empty if fully grounded)"],
  "echo_traps": [{{"draft_text": "string", "posting_text": "string", "suggested_rewrite": "string"}}],
  "style_notes": ["string"],
  "revised_profile_statement": "string or empty if ok",
  "revised_cover_letter": null or {{same cover_letter object with fixes applied}}
}}

Candidate Profile:
{prof_json}

Draft JSON:
{json.dumps(draft, ensure_ascii=False)[:draft_slice_2]}

Job Posting:
{job.cleaned_description[:desc_limit_2]}"""

    review = await call_llm_json(REVIEWER_SYSTEM, review_prompt, config, temperature=0.1, max_tokens=review_max_toks)

    if not isinstance(draft, dict):
        draft = {}
    if not isinstance(review, dict):
        review = {}
    cv_data = draft.get("cv") if isinstance(draft.get("cv"), dict) else {}
    if isinstance(review.get("revised_profile_statement"), str) and review.get("revised_profile_statement"):
        cv_data["profile_statement"] = review["revised_profile_statement"]
    cl_raw = review.get("revised_cover_letter") if isinstance(review.get("revised_cover_letter"), dict) else draft.get("cover_letter")
    cl_data = cl_raw if isinstance(cl_raw, dict) else {}

    cv_latex = render_moderncv_latex(profile, cv_data)
    cl_latex = render_cover_letter_latex(profile, job, cl_data)
    raw_form = draft.get("form_answers") if isinstance(draft.get("form_answers"), dict) else {}
    form_answers = raw_form if include_form_answers else {}

    return {
        "cv_latex": cv_latex,
        "cover_letter_latex": cl_latex,
        "reviewer_feedback": {
            "grounding_issues": review.get("grounding_issues") if isinstance(review.get("grounding_issues"), list) else [],
            "style_notes": review.get("style_notes") if isinstance(review.get("style_notes"), list) else [],
        },
        "echo_traps": review.get("echo_traps") if isinstance(review.get("echo_traps"), list) else [],
        "form_answers": form_answers,
    }
