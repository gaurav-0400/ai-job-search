import asyncio
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote_plus, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.services.posting_guard import sanitize_html, sanitize_text


@dataclass
class FetchedJob:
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
    raw_description: str
    cleaned_description: str
    guard_verdict: str
    guard_findings: dict


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug or "unknown"


def make_job_key(company: str, title: str, url: str = "") -> str:
    """Create a deterministic, length-capped canonical deduplication key."""
    c_slug = _slugify(company)[:40]
    t_slug = _slugify(title)[:80]
    full_slug = f"{c_slug}_{t_slug}"
    if len(full_slug) > 110 or not company or not title:
        digest = hashlib.sha1(f"{company}|{title}|{url}".encode("utf-8")).hexdigest()[:8]
        return f"{full_slug[:100]}-{digest}"
    return full_slug


async def is_allowed_by_robots(url: str) -> bool:
    """Check robots.txt politely before fetching a third-party URL."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(robots_url, headers={"User-Agent": "AiJobSearchBot/1.0"})
        if resp.status_code == 404:
            return True
        if resp.status_code >= 400:
            return False
        rp = RobotFileParser()
        rp.parse(resp.text.splitlines())
        return rp.can_fetch("*", url) and rp.can_fetch("AiJobSearchBot", url)
    except Exception:
        return False


async def fetch_single_url(url: str, *, title_hint: str = "", company_hint: str = "", location_hint: str = "") -> FetchedJob:
    """Fetch a single job posting URL, check robots.txt, and run posting_guard."""
    allowed = await is_allowed_by_robots(url)
    if not allowed:
        raise ValueError(
            "This site's robots.txt does not allow automated fetching (or could not be verified). "
            "Paste the job description text directly instead."
        )

    async with httpx.AsyncClient(
        timeout=20.0,
        follow_redirects=True,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/json",
        },
    ) as client:
        resp = await client.get(url)
    if resp.status_code >= 400:
        raise ValueError(f"Failed to fetch URL (HTTP {resp.status_code}). Paste the job text directly.")

    raw_html = resp.text
    parsed = urlparse(str(resp.url))
    host = parsed.netloc.lower()

    title = title_hint
    company = company_hint or host.split(".")[0]
    location = location_hint
    posted_date = None
    emp_type = None
    extracted_html = raw_html

    # Support Ashby SPA embedded __appData
    if "ashbyhq.com" in host:
        m = re.search(r"window\.__appData\s*=\s*(\{.*?\});", raw_html)
        if m:
            try:
                app_data = json.loads(m.group(1))
                posting = app_data.get("posting") or {}
                title = title or posting.get("title") or ""
                location = location or posting.get("locationName") or ""
                emp_type = _norm_emp_type(posting.get("employmentType"))
                posted_date = (posting.get("publishedDate") or "")[:10] or None
                if posting.get("descriptionHtml"):
                    extracted_html = posting["descriptionHtml"]
            except json.JSONDecodeError:
                pass
        dp = re.search(r'"datePosted"\s*:\s*"(\d{4}-\d{2}-\d{2})', raw_html)
        if dp and not posted_date:
            posted_date = dp.group(1)

    guard = sanitize_html(extracted_html)
    if not title:
        t_match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.I | re.S)
        if t_match:
            title = re.sub(r"\s+", " ", t_match.group(1)).strip()[:160]
    title = title or "Imported Job Posting"

    return FetchedJob(
        job_key=make_job_key(company, title, str(resp.url)),
        title=title,
        company=company,
        location=location,
        url=str(resp.url),
        source="url_import",
        portal=host,
        employment_type=emp_type,
        posted_date=posted_date,
        deadline=None,
        raw_description=extracted_html[:50000],
        cleaned_description=guard.cleaned_text[:30000],
        guard_verdict=guard.verdict,
        guard_findings=guard.findings,
    )


def _norm_emp_type(val: str | None) -> str | None:
    if not val:
        return None
    low = val.lower()
    if "full" in low:
        return "full_time"
    if "part" in low:
        return "part_time"
    if "contract" in low:
        return "contract"
    if "freelance" in low:
        return "freelance"
    return None


async def scrape_greenhouse_board(slug: str, company_name: str = "", limit: int = 15) -> list[FetchedJob]:
    """Fetch public job listings from Greenhouse's free boards API."""
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url)
    if resp.status_code >= 400:
        return []
    jobs_raw = resp.json().get("jobs", [])[:limit]
    company = company_name or slug.replace("-", " ").title()
    results: list[FetchedJob] = []
    for item in jobs_raw:
        title = item.get("title", "")
        loc = (item.get("location") or {}).get("name", "")
        job_url = item.get("absolute_url", "")
        content_html = item.get("content", "") or ""
        guard = sanitize_html(content_html)
        posted = (item.get("updated_at") or item.get("first_published") or "")[:10] or None
        if title and job_url and guard.cleaned_text:
            results.append(
                FetchedJob(
                    job_key=make_job_key(company, title, job_url),
                    title=title,
                    company=company,
                    location=loc,
                    url=job_url,
                    source="greenhouse_api",
                    portal="greenhouse.io",
                    employment_type=None,
                    posted_date=posted,
                    deadline=None,
                    raw_description=content_html[:50000],
                    cleaned_description=guard.cleaned_text[:30000],
                    guard_verdict=guard.verdict,
                    guard_findings=guard.findings,
                )
            )
    return results


async def scrape_lever_board(slug: str, company_name: str = "", limit: int = 15) -> list[FetchedJob]:
    """Fetch public job listings from Lever's free postings API."""
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url)
    if resp.status_code >= 400:
        return []
    items = resp.json()
    if not isinstance(items, list):
        return []
    company = company_name or slug.replace("-", " ").title()
    results: list[FetchedJob] = []
    for item in items[:limit]:
        title = item.get("text", "")
        cats = item.get("categories") or {}
        loc = cats.get("location", "")
        emp = _norm_emp_type(cats.get("commitment"))
        job_url = item.get("hostedUrl", "")
        desc = item.get("descriptionPlain", "") or ""
        lists_text = "\n".join(
            f"{sec.get('text', '')}\n" + re.sub(r"<[^>]+>", " ", sec.get("content", ""))
            for sec in item.get("lists", [])
        )
        guard = sanitize_text(f"{desc}\n\n{lists_text}".strip())
        created_ms = item.get("createdAt")
        posted = (
            datetime.fromtimestamp(created_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            if isinstance(created_ms, (int, float))
            else None
        )
        if title and job_url and guard.cleaned_text:
            results.append(
                FetchedJob(
                    job_key=make_job_key(company, title, job_url),
                    title=title,
                    company=company,
                    location=loc,
                    url=job_url,
                    source="lever_api",
                    portal="lever.co",
                    employment_type=emp,
                    posted_date=posted,
                    deadline=None,
                    raw_description=desc[:50000],
                    cleaned_description=guard.cleaned_text[:30000],
                    guard_verdict=guard.verdict,
                    guard_findings=guard.findings,
                )
            )
    return results


async def scrape_ashby_board(slug: str, company_name: str = "", limit: int = 15) -> list[FetchedJob]:
    """Fetch public job listings from Ashby's free posting API."""
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url)
    if resp.status_code >= 400:
        return []
    jobs_raw = resp.json().get("jobs", [])[:limit]
    company = company_name or slug.replace("-", " ").title()
    results: list[FetchedJob] = []
    for item in jobs_raw:
        title = item.get("title", "")
        loc = item.get("location", "") or ""
        job_url = item.get("jobUrl", "")
        emp = _norm_emp_type(item.get("employmentType"))
        posted = (item.get("publishedAt") or "")[:10] or None
        desc_html = item.get("descriptionHtml", "") or item.get("descriptionPlain", "") or ""
        guard = sanitize_html(desc_html) if "<" in desc_html else sanitize_text(desc_html)
        if title and job_url and guard.cleaned_text:
            results.append(
                FetchedJob(
                    job_key=make_job_key(company, title, job_url),
                    title=title,
                    company=company,
                    location=loc,
                    url=job_url,
                    source="ashby_api",
                    portal="ashbyhq.com",
                    employment_type=emp,
                    posted_date=posted,
                    deadline=None,
                    raw_description=desc_html[:50000],
                    cleaned_description=guard.cleaned_text[:30000],
                    guard_verdict=guard.verdict,
                    guard_findings=guard.findings,
                )
            )
    return results


async def scrape_remoteok(keywords: list[str], limit: int = 15) -> list[FetchedJob]:
    """Fetch free public tech listings from RemoteOK API filtered by user keywords."""
    async with httpx.AsyncClient(timeout=15.0, headers={"User-Agent": "AiJobSearchApp/1.0"}) as client:
        resp = await client.get("https://remoteok.com/api")
    if resp.status_code >= 400:
        return []
    data = resp.json()
    kw_lower = [k.lower() for k in keywords if k.strip()]
    results: list[FetchedJob] = []
    for item in data[1:] if isinstance(data, list) else []:
        title = item.get("position", "")
        company = item.get("company", "")
        tags = " ".join(item.get("tags") or [])
        haystack = f"{title} {tags}".lower()
        if kw_lower and not any(k in haystack for k in kw_lower):
            continue
        desc = item.get("description", "") or ""
        guard = sanitize_html(desc) if "<" in desc else sanitize_text(desc)
        job_url = item.get("url", "")
        posted = (item.get("date") or "")[:10] or None
        if title and company and job_url and guard.cleaned_text:
            results.append(
                FetchedJob(
                    job_key=make_job_key(company, title, job_url),
                    title=title,
                    company=company,
                    location=item.get("location") or "Remote",
                    url=job_url,
                    source="remoteok_api",
                    portal="remoteok.com",
                    employment_type="full_time",
                    posted_date=posted,
                    deadline=None,
                    raw_description=desc[:50000],
                    cleaned_description=guard.cleaned_text[:30000],
                    guard_verdict=guard.verdict,
                    guard_findings=guard.findings,
                )
            )
            if len(results) >= limit:
                break
    return results


async def scrape_zohorecruit_board(slug: str, company_name: str = "", limit: int = 50) -> list[FetchedJob]:
    """Fetch public job openings from a company's Zoho Recruit careers portal ({slug}.zohorecruit.com)."""
    base_url = f"https://{slug}.zohorecruit.com/jobs/Careers"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"}
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
        resp = await client.get(base_url)
        if resp.status_code >= 400:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        jobs_input = soup.find("input", {"id": "jobs"})
        if not jobs_input or not jobs_input.get("value"):
            return []
        try:
            raw_jobs = json.loads(jobs_input["value"])
        except json.JSONDecodeError:
            return []

        company = company_name or slug.replace("-", " ").title()
        candidates = [j for j in raw_jobs if j.get("Publish", True)][:limit]

        sem = asyncio.Semaphore(6)

        async def fetch_detail(j: dict) -> FetchedJob | None:
            jid = str(j.get("id") or "").strip()
            title = (j.get("Posting_Title") or j.get("Job_Opening_Name") or "").strip()
            if not jid or not title:
                return None
            loc_parts = [p for p in [j.get("City"), j.get("State"), j.get("Country")] if p]
            loc = ", ".join(dict.fromkeys(str(p).strip() for p in loc_parts))
            if j.get("Remote_Job") and "remote" not in loc.lower():
                loc = f"{loc} (Remote)".strip()
            slug_title = re.sub(r"[^a-zA-Z0-9]+", "-", title).strip("-") or "job"
            job_url = f"https://{slug}.zohorecruit.com/jobs/Careers/{jid}/{slug_title}"

            desc_html = j.get("Job_Description") or ""
            if not desc_html:
                async with sem:
                    try:
                        dresp = await client.get(job_url)
                        if dresp.status_code == 200:
                            # Zoho Recruit embeds job detail JSON in a <script> with \x22 quotes
                            m_desc = re.search(
                                r'\\x22Job_Description\\x22\s*:\s*\\x22(.*?)\\x22(?:\s*,|\s*\})',
                                dresp.text,
                                re.S,
                            )
                            if m_desc:
                                raw_esc = m_desc.group(1)
                                raw_esc = raw_esc.replace(r"\x22", '"').replace(r"\/", "/").replace(r"\-", "-").replace(r'\"', '"')
                                desc_html = raw_esc
                            if not desc_html:
                                dsoup = BeautifulSoup(dresp.text, "html.parser")
                                meta_desc = dsoup.find("meta", attrs={"name": "description"})
                                if meta_desc and meta_desc.get("content"):
                                    desc_html = meta_desc["content"]
                    except Exception:
                        pass

            fallback_summary = (
                f"{title} at {company}. Location: {loc or 'India'}. "
                f"Industry: {j.get('Industry', '')}. Type: {j.get('Job_Type', '')}."
            )
            body = desc_html or fallback_summary
            guard = sanitize_html(body) if "<" in body else sanitize_text(body)
            if not guard.cleaned_text:
                return None

            return FetchedJob(
                job_key=make_job_key(company, title, job_url),
                title=title,
                company=company,
                location=loc,
                url=job_url,
                source="zohorecruit",
                portal="zohorecruit.com",
                employment_type=_norm_emp_type(j.get("Job_Type")),
                posted_date=None,
                deadline=None,
                raw_description=body[:50000],
                cleaned_description=guard.cleaned_text[:30000],
                guard_verdict=guard.verdict,
                guard_findings=guard.findings,
            )

        rows = await asyncio.gather(*(fetch_detail(j) for j in candidates))
        return [r for r in rows if r is not None]


async def scrape_keka_board(slug: str, company_name: str = "", limit: int = 50) -> list[FetchedJob]:
    """Fetch public job openings from a company's Keka Hire careers portal ({slug}.keka.com)."""
    careers_url = f"https://{slug}.keka.com/careers"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"}
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
        resp = await client.get(careers_url)
        if resp.status_code >= 400:
            return []
        uuids = re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", resp.text)
        if not uuids:
            return []
        tenant_id = uuids[0]
        api_url = f"https://{slug}.keka.com/careers/api/embedjobs/default/active/{tenant_id}"
        aresp = await client.get(api_url)
        if aresp.status_code >= 400:
            return []
        try:
            items = aresp.json()
        except Exception:
            return []
        if not isinstance(items, list):
            return []

    company = company_name or slug.replace("-", " ").title()
    results: list[FetchedJob] = []
    for item in items[:limit]:
        jid = item.get("id")
        title = (item.get("title") or "").strip()
        if not jid or not title:
            continue
        locs = item.get("jobLocations") or []
        loc_strs = []
        for l in locs:
            parts = [p for p in [l.get("city"), l.get("state"), l.get("countryName")] if p]
            if parts:
                loc_strs.append(", ".join(parts))
        loc = " | ".join(dict.fromkeys(loc_strs))
        job_url = f"https://{slug}.keka.com/careers/jobdetails/{jid}"
        desc_html = item.get("description") or ""
        guard = sanitize_html(desc_html) if "<" in desc_html else sanitize_text(desc_html)
        posted = (item.get("publishedDate") or "")[:10] or None
        if guard.cleaned_text:
            results.append(
                FetchedJob(
                    job_key=make_job_key(company, title, job_url),
                    title=title,
                    company=company,
                    location=loc,
                    url=job_url,
                    source="keka_api",
                    portal="keka.com",
                    employment_type=_norm_emp_type(item.get("jobTypeName")),
                    posted_date=posted,
                    deadline=None,
                    raw_description=desc_html[:50000],
                    cleaned_description=guard.cleaned_text[:30000],
                    guard_verdict=guard.verdict,
                    guard_findings=guard.findings,
                )
            )
    return results


async def scrape_smartrecruiters_board(slug: str, company_name: str = "", limit: int = 50) -> list[FetchedJob]:
    """Fetch public India postings from SmartRecruiters' free public postings API."""
    list_url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit={min(limit, 100)}&country=in"
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(list_url)
        if resp.status_code >= 400:
            return []
        content = resp.json().get("content") or []
        company = company_name or slug
        sem = asyncio.Semaphore(6)

        async def fetch_one(item: dict) -> FetchedJob | None:
            pid = item.get("id")
            title = (item.get("name") or "").strip()
            if not pid or not title:
                return None
            loc_obj = item.get("location") or {}
            loc_parts = [p for p in [loc_obj.get("city"), loc_obj.get("region"), loc_obj.get("country")] if p]
            loc = ", ".join(str(p).strip() for p in loc_parts)
            posted = (item.get("releasedDate") or "")[:10] or None
            job_url = f"https://jobs.smartrecruiters.com/{slug}/{pid}"
            desc_parts: list[str] = []
            async with sem:
                try:
                    dresp = await client.get(
                        f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{pid}"
                    )
                    if dresp.status_code == 200:
                        djson = dresp.json()
                        job_url = djson.get("applyUrl") or djson.get("postingUrl") or job_url
                        sections = (djson.get("jobAd") or {}).get("sections") or {}
                        for sec in sections.values():
                            if isinstance(sec, dict) and sec.get("text"):
                                desc_parts.append(sec["text"])
                except Exception:
                    pass
            raw_body = "\n".join(desc_parts) or title
            guard = sanitize_html(raw_body) if "<" in raw_body else sanitize_text(raw_body)
            if not guard.cleaned_text:
                return None
            return FetchedJob(
                job_key=make_job_key(company, title, job_url),
                title=title,
                company=company,
                location=loc,
                url=job_url,
                source="smartrecruiters_api",
                portal="smartrecruiters.com",
                employment_type=_norm_emp_type((item.get("typeOfEmployment") or {}).get("label")),
                posted_date=posted,
                deadline=None,
                raw_description=raw_body[:50000],
                cleaned_description=guard.cleaned_text[:30000],
                guard_verdict=guard.verdict,
                guard_findings=guard.findings,
            )

        rows = await asyncio.gather(*(fetch_one(it) for it in content[:limit]))
        return [r for r in rows if r is not None]


async def scrape_workable_board(slug: str, company_name: str = "", limit: int = 50) -> list[FetchedJob]:
    """Fetch public job listings from Workable's public v3/v2 account APIs."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"}
    list_url = f"https://apply.workable.com/api/v3/accounts/{slug}/jobs"
    raw_items: list[dict] = []
    next_page: str | None = None

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
        for _ in range(4):
            body: dict = {"query": "", "location": [], "department": [], "worktype": [], "remote": []}
            if next_page:
                body["token"] = next_page
            resp = await client.post(list_url, json=body)
            if resp.status_code >= 400:
                break
            data = resp.json()
            batch = data.get("results") or []
            raw_items.extend(batch)
            next_page = data.get("nextPage")
            if not next_page or len(raw_items) >= limit * 2:
                break

        if not raw_items:
            return []

        # Put India/Remote entries first before limiting detail calls
        def _loc_prio(it: dict) -> int:
            loc = it.get("location") or {}
            txt = f"{loc.get('country', '')} {loc.get('city', '')}".lower()
            if "india" in txt or loc.get("countryCode") == "IN":
                return 0
            if it.get("remote"):
                return 1
            return 2

        raw_items.sort(key=_loc_prio)
        candidates = raw_items[:limit]
        company = company_name or slug.replace("-", " ").title()
        sem = asyncio.Semaphore(6)

        async def fetch_detail(item: dict) -> FetchedJob | None:
            sc = (item.get("shortcode") or "").strip()
            title = (item.get("title") or "").strip()
            if not sc or not title:
                return None
            loc_obj = item.get("location") or {}
            loc_parts = [p for p in [loc_obj.get("city"), loc_obj.get("region"), loc_obj.get("country")] if p]
            loc = ", ".join(dict.fromkeys(str(p).strip() for p in loc_parts))
            if item.get("remote") and "remote" not in loc.lower():
                loc = f"{loc} (Remote)".strip()
            job_url = f"https://apply.workable.com/{slug}/j/{sc}/"
            posted = (item.get("published") or "")[:10] or None

            desc_html = ""
            async with sem:
                try:
                    dresp = await client.get(f"https://apply.workable.com/api/v2/accounts/{slug}/jobs/{sc}")
                    if dresp.status_code == 200:
                        djson = dresp.json()
                        desc_html = "\n".join(
                            p for p in [djson.get("description") or "", djson.get("requirements") or ""] if p
                        )
                except Exception:
                    pass
            raw_body = desc_html or f"{title} at {company}. Location: {loc}."
            guard = sanitize_html(raw_body) if "<" in raw_body else sanitize_text(raw_body)
            if not guard.cleaned_text:
                return None
            return FetchedJob(
                job_key=make_job_key(company, title, job_url),
                title=title,
                company=company,
                location=loc,
                url=job_url,
                source="workable_api",
                portal="workable.com",
                employment_type=_norm_emp_type(item.get("type")),
                posted_date=posted,
                deadline=None,
                raw_description=raw_body[:50000],
                cleaned_description=guard.cleaned_text[:30000],
                guard_verdict=guard.verdict,
                guard_findings=guard.findings,
            )

        rows = await asyncio.gather(*(fetch_detail(it) for it in candidates))
        return [r for r in rows if r is not None]


async def scrape_recruitee_board(slug: str, company_name: str = "", limit: int = 50) -> list[FetchedJob]:
    """Fetch public job listings from Recruitee's public offers JSON API."""
    url = f"https://{slug}.recruitee.com/api/offers"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"}
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
        resp = await client.get(url)
    if resp.status_code >= 400:
        return []
    offers = resp.json().get("offers") or []
    if not isinstance(offers, list):
        return []

    def _loc_prio(it: dict) -> int:
        txt = f"{it.get('country', '')} {it.get('location', '')} {it.get('city', '')}".lower()
        if "india" in txt or it.get("country_code") == "IN":
            return 0
        if it.get("remote"):
            return 1
        return 2

    offers.sort(key=_loc_prio)
    company = company_name or (offers[0].get("company_name") if offers else "") or slug.replace("-", " ").title()
    results: list[FetchedJob] = []
    for item in offers[:limit]:
        if item.get("status") and item.get("status") != "published":
            continue
        title = (item.get("title") or "").strip()
        job_url = (item.get("careers_url") or item.get("careers_apply_url") or "").strip()
        if not title or not job_url:
            continue
        loc = (item.get("location") or "").strip()
        if not loc:
            parts = [p for p in [item.get("city"), item.get("state_name"), item.get("country")] if p]
            loc = ", ".join(dict.fromkeys(str(p).strip() for p in parts))
        if item.get("remote") and "remote" not in loc.lower():
            loc = f"{loc} (Remote)".strip()
        posted = (item.get("published_at") or item.get("created_at") or "")[:10] or None
        raw_body = "\n".join(p for p in [item.get("description") or "", item.get("requirements") or ""] if p)
        guard = sanitize_html(raw_body) if "<" in raw_body else sanitize_text(raw_body or title)
        if not guard.cleaned_text:
            continue
        results.append(
            FetchedJob(
                job_key=make_job_key(company, title, job_url),
                title=title,
                company=company,
                location=loc,
                url=job_url,
                source="recruitee_api",
                portal="recruitee.com",
                employment_type=_norm_emp_type(item.get("employment_type_code")),
                posted_date=posted,
                deadline=None,
                raw_description=raw_body[:50000],
                cleaned_description=guard.cleaned_text[:30000],
                guard_verdict=guard.verdict,
                guard_findings=guard.findings,
            )
        )
    return results


INDIAN_PORTALS = [
    {"id": "naukri", "name": "Naukri.com", "domain": "naukri.com"},
    {"id": "linkedin", "name": "LinkedIn Jobs", "domain": "linkedin.com/jobs"},
    {"id": "indeed", "name": "Indeed India", "domain": "in.indeed.com"},
    {"id": "instahyre", "name": "Instahyre", "domain": "instahyre.com"},
    {"id": "wellfound", "name": "Wellfound", "domain": "wellfound.com"},
    {"id": "cutshort", "name": "Cutshort", "domain": "cutshort.io"},
    {"id": "hirist", "name": "Hirist", "domain": "hirist.tech"},
    {"id": "foundit", "name": "Foundit", "domain": "foundit.in"},
    {"id": "iimjobs", "name": "iimjobs", "domain": "iimjobs.com"},
]


def build_indian_portal_search_links(
    target_roles: list[str] | None = None,
    preferred_locations: list[str] | None = None,
    max_age_days: int | None = 10,
) -> list[dict[str, str]]:
    """Generate direct pre-filtered search URLs + Google site: queries for the 9 Indian portals."""
    role_str = ", ".join((target_roles or [])[:3]) or "Python Developer, AI/ML Engineer, Backend Developer"
    core_kw = "Python AI ML Backend Software Developer SQL PostgreSQL MongoDB"
    locs = [l.strip() for l in (preferred_locations or []) if l.strip()] or [
        "Noida",
        "Gurugram",
        "Mohali",
        "Bengaluru",
        "Pune",
        "Mumbai",
        "Hyderabad",
    ]
    city_expr = " OR ".join(locs[:6])
    tbs = "qdr:w" if (max_age_days or 10) <= 10 else "qdr:m"
    q_roles = '("Python Developer" OR "Backend Developer" OR "AI/ML" OR "Software Developer")'
    q_skills = '(SQL OR PostgreSQL OR MongoDB OR FastAPI OR Django)'

    direct_urls = {
        "naukri": (
            f"https://www.naukri.com/python-backend-ai-ml-developer-jobs"
            f"?k={quote_plus('python, ai ml, backend developer, sql, postgresql, mongodb')}&experience=1&jobAge={max_age_days or 10}"
        ),
        "linkedin": (
            f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(core_kw)}"
            f"&location={quote_plus('India')}&f_TPR=r{max(1, (max_age_days or 10)) * 86400}"
        ),
        "indeed": f"https://in.indeed.com/jobs?q={quote_plus(core_kw)}&l={quote_plus('India')}&fromage={max_age_days or 10}",
        "instahyre": "https://www.instahyre.com/search-jobs/",
        "wellfound": "https://wellfound.com/role/l/software-engineer/india",
        "cutshort": "https://cutshort.io/jobs/python-jobs",
        "hirist": f"https://www.hirist.tech/search/{quote_plus('python ai ml backend sql')}",
        "foundit": f"https://www.foundit.in/srp/results?query={quote_plus(core_kw)}&locations=India",
        "iimjobs": f"https://www.iimjobs.com/search/{quote_plus('python ai backend developer')}",
    }

    links: list[dict[str, str]] = []
    for p in INDIAN_PORTALS:
        google_q = f'site:{p["domain"]} {q_roles} {q_skills} ({city_expr} OR India)'
        links.append(
            {
                "id": p["id"],
                "name": p["name"],
                "domain": p["domain"],
                "direct_url": direct_urls[p["id"]],
                "google_url": f"https://www.google.com/search?q={quote_plus(google_q)}&tbs={tbs}",
                "role_hint": role_str,
            }
        )
    return links


def _infer_portal_domain(url: str) -> str:
    host = urlparse(url).netloc.lower().lstrip("www.")
    for p in INDIAN_PORTALS:
        base_dom = p["domain"].split("/")[0].replace("in.", "")
        if base_dom in host:
            return p["domain"].split("/")[0]
    return host or "websearch"


async def scrape_indian_portals_search(
    provider: str,
    api_key: str,
    target_roles: list[str] | None = None,
    skills_list: list[str] | None = None,
    locations: list[str] | None = None,
    max_age_days: int | None = 10,
    limit: int = 30,
) -> list[FetchedJob]:
    """Fetch latest India Python/AI/Backend/DB jobs across the 9 Indian portals via Tavily or Serper API."""
    prov = (provider or "").strip().lower()
    key = (api_key or "").strip()
    if prov not in {"tavily", "serper"} or not key:
        return []

    role_terms = (target_roles or [])[:4] or [
        "Python Developer",
        "AI/ML Engineer",
        "Backend Developer",
        "Software Developer",
    ]
    role_or = " OR ".join(f'"{r}"' for r in role_terms)
    skill_terms = (skills_list or [])[:5] or ["Python", "SQL", "PostgreSQL", "MongoDB", "FastAPI"]
    skill_or = " OR ".join(skill_terms)
    loc_terms = (locations or [])[:5] or ["Noida", "Gurugram", "Mohali", "Bengaluru", "Pune", "Mumbai", "Hyderabad"]
    loc_or = " OR ".join(loc_terms)

    queries_and_domains = [
        (
            f"({role_or}) ({skill_or}) ({loc_or} OR India) jobs",
            ["naukri.com", "linkedin.com", "in.indeed.com"],
        ),
        (
            f"(Python OR \"AI/ML\" OR \"Backend Developer\" OR \"Software Developer\") (SQL OR PostgreSQL OR MongoDB OR Django OR FastAPI) ({loc_or} OR India)",
            ["instahyre.com", "wellfound.com", "cutshort.io", "hirist.tech", "foundit.in", "iimjobs.com"],
        ),
    ]

    raw_hits: list[dict] = []
    async with httpx.AsyncClient(timeout=25.0) as client:
        if prov == "tavily":
            for q_text, domains in queries_and_domains:
                payload = {
                    "api_key": key,
                    "query": q_text,
                    "search_depth": "basic",
                    "max_results": 15,
                    "include_domains": domains,
                    "days": max(1, min(int(max_age_days or 10), 30)),
                }
                resp = await client.post("https://api.tavily.com/search", json=payload)
                if resp.status_code == 200:
                    for item in resp.json().get("results") or []:
                        raw_hits.append(
                            {
                                "title": item.get("title") or "",
                                "url": item.get("url") or "",
                                "snippet": item.get("content") or "",
                                "published_date": (item.get("published_date") or "")[:10] or None,
                            }
                        )
        elif prov == "serper":
            tbs = "qdr:w" if (max_age_days or 10) <= 10 else "qdr:m"
            for q_text, domains in queries_and_domains:
                site_or = " OR ".join(f"site:{d}" for d in domains)
                payload = {
                    "q": f"({site_or}) {q_text}",
                    "gl": "in",
                    "num": 15,
                    "tbs": tbs,
                }
                resp = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": key, "Content-Type": "application/json"},
                    json=payload,
                )
                if resp.status_code == 200:
                    for item in resp.json().get("organic") or []:
                        raw_hits.append(
                            {
                                "title": item.get("title") or "",
                                "url": item.get("link") or "",
                                "snippet": item.get("snippet") or "",
                                "published_date": None,
                            }
                        )

    seen_urls: set[str] = set()
    results: list[FetchedJob] = []
    for hit in raw_hits:
        url = (hit.get("url") or "").strip()
        raw_title = (hit.get("title") or "").strip()
        snippet = (hit.get("snippet") or "").strip()
        if not url or not raw_title or url in seen_urls:
            continue
        seen_urls.add(url)

        # Split common "Role - Company | Portal" headlines cleanly without inventing company
        clean_title = re.sub(r"\s*[\|\-–]\s*(Naukri\.com|LinkedIn|Indeed|Instahyre|Wellfound|Hirist|Cutshort|Foundit|iimjobs).*$", "", raw_title, flags=re.I).strip()
        parts = [p.strip() for p in re.split(r"\s+[-–]\s+|\s+at\s+", clean_title, maxsplit=1) if p.strip()]
        role_title = parts[0] if parts else clean_title
        company = parts[1] if len(parts) > 1 else _infer_portal_domain(url)

        guard = sanitize_text(f"{raw_title}\n{snippet}\nSource URL: {url}")
        if not guard.cleaned_text:
            continue
        portal_dom = _infer_portal_domain(url)
        results.append(
            FetchedJob(
                job_key=make_job_key(company, role_title, url),
                title=role_title[:500],
                company=company[:255],
                location="India",
                url=url,
                source=f"{prov}_portal_search",
                portal=portal_dom,
                employment_type=None,
                posted_date=hit.get("published_date"),
                deadline=None,
                raw_description=snippet[:50000],
                cleaned_description=guard.cleaned_text[:30000],
                guard_verdict=guard.verdict,
                guard_findings=guard.findings,
            )
        )
        if len(results) >= limit:
            break
    return results


async def scrape_arbeitnow(keywords: list[str], limit: int = 15) -> list[FetchedJob]:
    """Fetch free public listings from Arbeitnow public job board API."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get("https://www.arbeitnow.com/api/job-board-api")
    if resp.status_code >= 400:
        return []
    items = resp.json().get("data", [])
    kw_lower = [k.lower() for k in keywords if k.strip()]
    results: list[FetchedJob] = []
    for item in items:
        title = item.get("title", "")
        company = item.get("company_name", "")
        tags = " ".join(item.get("tags") or [])
        haystack = f"{title} {tags}".lower()
        if kw_lower and not any(k in haystack for k in kw_lower):
            continue
        desc = item.get("description", "") or ""
        guard = sanitize_html(desc)
        job_url = item.get("url", "")
        created_s = item.get("created_at")
        posted = (
            datetime.fromtimestamp(created_s, tz=timezone.utc).strftime("%Y-%m-%d")
            if isinstance(created_s, (int, float))
            else None
        )
        if title and company and job_url and guard.cleaned_text:
            results.append(
                FetchedJob(
                    job_key=make_job_key(company, title, job_url),
                    title=title,
                    company=company,
                    location=item.get("location") or ("Remote" if item.get("remote") else ""),
                    url=job_url,
                    source="arbeitnow_api",
                    portal="arbeitnow.com",
                    employment_type=None,
                    posted_date=posted,
                    deadline=None,
                    raw_description=desc[:50000],
                    cleaned_description=guard.cleaned_text[:30000],
                    guard_verdict=guard.verdict,
                    guard_findings=guard.findings,
                )
            )
            if len(results) >= limit:
                break
    return results

