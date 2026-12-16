import html
import re
from dataclasses import dataclass, field
from bs4 import BeautifulSoup, Comment

INVISIBLE_CHARS = {
    "\u200b", "\u200c", "\u200d", "\u200e", "\u200f",
    "\ufeff", "\u2060", "\u2061", "\u2062", "\u2063", "\u2064",
    "\u00ad",
}

INSTRUCTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"system\s+prompt|you\s+are\s+now\s+|disregard\s+earlier", re.I),
    re.compile(r"(execute|run)\s+(this\s+)?(command|bash|shell|curl)", re.I),
    re.compile(r"(exfiltrate|send|post)\s+.*?(secret|token|key|password|env)", re.I),
]

HIDDEN_STYLE_RE = re.compile(
    r"(display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?\b|font-size\s*:\s*0(?:px|pt|em)?\b)",
    re.I,
)


@dataclass
class GuardResult:
    cleaned_text: str
    verdict: str
    findings: dict = field(default_factory=dict)


def sanitize_text(raw_text: str) -> GuardResult:
    """Sanitize plain job description text against invisible characters and prompt injection."""
    if not raw_text or not raw_text.strip():
        return GuardResult(
            cleaned_text="",
            verdict="posting_guard: refused (no text to evaluate)",
            findings={"hidden_blocks": 0, "invisible_chars": 0, "instruction_like": [], "hidden_urls": 0},
        )

    invisible_count = sum(raw_text.count(ch) for ch in INVISIBLE_CHARS)
    cleaned = raw_text
    for ch in INVISIBLE_CHARS:
        cleaned = cleaned.replace(ch, "")

    cleaned = html.unescape(cleaned)
    lines = [line.strip() for line in cleaned.splitlines()]
    flagged_lines: list[str] = []
    safe_lines: list[str] = []
    for line in lines:
        if any(pat.search(line) for pat in INSTRUCTION_PATTERNS):
            flagged_lines.append(line[:180])
        elif line:
            safe_lines.append(line)

    final_text = "\n".join(safe_lines)
    if flagged_lines or invisible_count > 10:
        verdict = (
            f"posting_guard: ⚠ flagged ({len(flagged_lines)} instruction-like lines, "
            f"{invisible_count} invisible chars removed)"
        )
    else:
        verdict = "posting_guard: clean"

    return GuardResult(
        cleaned_text=final_text,
        verdict=verdict,
        findings={
            "hidden_blocks": 0,
            "invisible_chars": invisible_count,
            "instruction_like": flagged_lines,
            "hidden_urls": 0,
        },
    )


def sanitize_html(raw_html: str) -> GuardResult:
    """Strip hidden HTML blocks, comments, scripts, invisible text, and instruction-shaped lines."""
    if not raw_html or not raw_html.strip():
        return sanitize_text("")

    soup = BeautifulSoup(raw_html, "html.parser")
    hidden_blocks = 0
    hidden_urls = 0

    for comment in soup.find_all(string=lambda t: isinstance(t, Comment)):
        hidden_blocks += 1
        comment.extract()

    for tag in soup.find_all(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()

    for tag in list(soup.find_all(True)):
        if tag.attrs is None:
            continue
        style = tag.get("style") or ""
        if HIDDEN_STYLE_RE.search(style) or tag.has_attr("hidden") or tag.get("aria-hidden") == "true":
            hidden_blocks += 1
            hidden_urls += len(tag.find_all("a", href=True))
            tag.decompose()

    text = soup.get_text(separator="\n")
    res = sanitize_text(text)
    res.findings["hidden_blocks"] = hidden_blocks
    res.findings["hidden_urls"] = hidden_urls
    if res.findings["instruction_like"] or res.findings["invisible_chars"] > 10:
        res.verdict = (
            f"posting_guard: ⚠ flagged ({hidden_blocks} hidden blocks, "
            f"{len(res.findings['instruction_like'])} instruction-like lines removed)"
        )
    elif res.cleaned_text:
        res.verdict = "posting_guard: clean"
    return res
