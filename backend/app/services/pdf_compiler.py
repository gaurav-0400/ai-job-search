import re
import shutil
import subprocess
from pathlib import Path

from pypdf import PdfReader

from app.core.config import settings
from app.models.profile import CandidateProfile

UNICODE_DASH_NEAR_YEAR = re.compile(r"(\d{4}\s*[\u2012\u2013\u2014\u2015]|[\u2012\u2013\u2014\u2015]\s*\d{4})")


def _compile_tex(cmd_bin: str, work_dir: Path, tex_name: str) -> tuple[bool, str]:
    """Run lualatex or xelatex up to 2 passes inside work_dir."""
    if not shutil.which(cmd_bin):
        return False, f"LaTeX binary '{cmd_bin}' not found on PATH."
    last_log = ""
    for _ in range(2):
        try:
            proc = subprocess.run(
                [cmd_bin, "-interaction=nonstopmode", "-halt-on-error", tex_name],
                cwd=str(work_dir),
                capture_output=True,
                text=True,
                timeout=90,
            )
        except Exception as exc:
            return False, f"LaTeX execution error ({cmd_bin}): {exc}"
        last_log = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode != 0:
            return False, last_log[-1500:]
    return True, "OK"


def compile_application_pdfs(
    app_dir: Path,
    cv_latex: str,
    cover_latex: str,
) -> dict:
    """Write .tex files to app_dir, copy cover.cls/OpenFonts, compile PDFs, and run ATS checks."""
    app_dir.mkdir(parents=True, exist_ok=True)
    cv_tex = app_dir / "cv.tex"
    cl_tex = app_dir / "cover_letter.tex"
    cv_tex.write_text(cv_latex, encoding="utf-8")
    cl_tex.write_text(cover_latex, encoding="utf-8")

    # Copy cover.cls & OpenFonts into app_dir for xelatex
    cl_tmpl_dir = settings.TEMPLATES_DIR / "cover_letter"
    if (cl_tmpl_dir / "cover.cls").is_file():
        shutil.copy2(cl_tmpl_dir / "cover.cls", app_dir / "cover.cls")
    if (cl_tmpl_dir / "OpenFonts").is_dir():
        shutil.copytree(cl_tmpl_dir / "OpenFonts", app_dir / "OpenFonts", dirs_exist_ok=True)

    cv_ok, cv_msg = _compile_tex(settings.LUALATEX_BIN, app_dir, "cv.tex")
    cl_ok, cl_msg = _compile_tex(settings.XELATEX_BIN, app_dir, "cover_letter.tex")

    cv_pdf = app_dir / "cv.pdf"
    cl_pdf = app_dir / "cover_letter.pdf"

    # Clean intermediate LaTeX artifacts
    for ext in (".aux", ".log", ".out", ".fls", ".fdb_latexmk", ".synctex.gz"):
        for f in app_dir.glob(f"*{ext}"):
            f.unlink(missing_ok=True)

    return {
        "cv_compiled": cv_ok and cv_pdf.is_file(),
        "cv_pdf_path": str(cv_pdf) if cv_ok and cv_pdf.is_file() else "",
        "cv_error": "" if cv_ok else cv_msg,
        "cover_compiled": cl_ok and cl_pdf.is_file(),
        "cover_pdf_path": str(cl_pdf) if cl_ok and cl_pdf.is_file() else "",
        "cover_error": "" if cl_ok else cl_msg,
    }


def verify_ats_pdf(
    pdf_path: Path,
    profile: CandidateProfile,
    required_keywords: list[str] | None = None,
    preferred_keywords: list[str] | None = None,
) -> dict:
    """Verify compiled CV PDF text layer via pypdf (page count, contact literal text, ASCII dates, keywords)."""
    if not pdf_path.is_file():
        return {"verified": False, "error": "PDF file not found"}

    reader = PdfReader(str(pdf_path))
    pages = len(reader.pages)
    extracted = "\n".join((p.extract_text() or "") for p in reader.pages)
    garbled = "(cid:" in extracted or "\ufffd" in extracted
    unicode_date_hits = UNICODE_DASH_NEAR_YEAR.findall(extracted)

    contact_checks = {}
    if profile.email:
        contact_checks["email"] = profile.email.lower() in extracted.lower()
    if profile.phone:
        digits = re.sub(r"\D", "", profile.phone)
        extracted_digits = re.sub(r"\D", "", extracted)
        contact_checks["phone"] = digits in extracted_digits if digits else True
    if profile.linkedin_url:
        slug = profile.linkedin_url.rstrip("/").split("/")[-1].lower()
        contact_checks["linkedin"] = slug in extracted.lower()
    if profile.github_url:
        slug = profile.github_url.rstrip("/").split("/")[-1].lower()
        contact_checks["github"] = slug in extracted.lower()

    lower_text = extracted.lower()
    keyword_table = []
    for kw in (required_keywords or []):
        keyword_table.append({"keyword": kw, "priority": "required", "covered": kw.lower() in lower_text})
    for kw in (preferred_keywords or []):
        keyword_table.append({"keyword": kw, "priority": "preferred", "covered": kw.lower() in lower_text})

    return {
        "verified": bool(extracted.strip()) and not garbled and not unicode_date_hits,
        "pages": pages,
        "page_budget_ok": pages == 2,
        "garbled": garbled,
        "ascii_dates_ok": len(unicode_date_hits) == 0,
        "unicode_date_hits": unicode_date_hits,
        "contact_checks": contact_checks,
        "keyword_coverage": keyword_table,
    }
