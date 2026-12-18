import { useEffect, useState } from "react";
import {
  Award,
  Calendar,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Globe,
  PlusCircle,
  Search,
  Trash2,
} from "lucide-react";
import api from "../api/client";

export default function ManualApplyView({ onSelectForApply }) {
  const [jobs, setJobs] = useState([]);
  const [portalLinks, setPortalLinks] = useState([]);
  const [serverSearchConfigured, setServerSearchConfigured] = useState(false);
  const [maxAgeDays, setMaxAgeDays] = useState(10);
  const [includePortalsSearch, setIncludePortalsSearch] = useState(
    () => localStorage.getItem("ai_job_portals_search") === "true"
  );
  const [searchProvider, setSearchProvider] = useState(
    () => localStorage.getItem("ai_job_search_provider") || "tavily"
  );
  const [searchApiKey, setSearchApiKey] = useState(
    () => localStorage.getItem("ai_job_search_key") || ""
  );
  const [importForm, setImportForm] = useState({
    url: "",
    title: "",
    company: "",
    location: "",
    raw_text: "",
  });
  const [showAllSaved, setShowAllSaved] = useState(false);
  const [expandedIds, setExpandedIds] = useState({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    loadJobs();
  }, []);

  useEffect(() => {
    loadPortalLinks();
  }, [maxAgeDays]);

  async function loadJobs() {
    try {
      const { data } = await api.get("/jobs");
      setJobs(data);
    } catch (e) {
      setErr(e.response?.data?.detail || "Failed to load saved jobs");
    }
  }

  async function loadPortalLinks() {
    try {
      const { data } = await api.get(`/jobs/portal-links?max_age_days=${maxAgeDays}`);
      setPortalLinks(data.links || []);
      setServerSearchConfigured(Boolean(data.server_search_configured));
    } catch {
      // ignore non-critical launcher fetch error
    }
  }

  async function runPortalSearchApi() {
    if (!serverSearchConfigured && !searchApiKey.trim()) {
      setErr("Paste a Tavily or Serper Search API key first (or use the Open / Google buttons above for free manual search).");
      return;
    }
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.post("/jobs/scrape", {
        include_ats_boards: false,
        include_remoteok: false,
        include_arbeitnow: false,
        include_portals_search: true,
        search_provider: searchProvider,
        search_api_key: searchApiKey.trim(),
        india_only: true,
        max_experience_years: 3,
        skip_senior_titles: true,
        match_target_roles: true,
        require_priority_stack: true,
        max_age_days: maxAgeDays,
        limit_per_source: 30,
      });
      if (data.errors?.length) setErr(data.errors.join(" | "));
      setMsg(
        `Searched 9 Indian portals: ${data.added_count} new matching job(s) added (${data.skipped_duplicates} duplicates skipped).`
      );
      await loadJobs();
    } catch (e) {
      setErr(e.response?.data?.detail || "Portal search failed");
    } finally {
      setBusy(false);
    }
  }

  async function runImport(e) {
    e.preventDefault();
    if (!importForm.url.trim() && !importForm.raw_text.trim()) {
      setErr("Paste a job URL or full job description text first.");
      return;
    }
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.post("/jobs/import", importForm);
      setMsg(`Imported "${data.title}" (${data.guard_verdict}). You can open it directly in Apply Studio below.`);
      setImportForm({ url: "", title: "", company: "", location: "", raw_text: "" });
      await loadJobs();
    } catch (e2) {
      setErr(e2.response?.data?.detail || "Import failed");
    } finally {
      setBusy(false);
    }
  }

  async function deleteJob(id) {
    try {
      await api.delete(`/jobs/${id}`);
      setJobs((prev) => prev.filter((j) => j.id !== id));
    } catch (e) {
      setErr(e.response?.data?.detail || "Failed to delete job");
    }
  }

  function toggleDetails(id) {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  const visibleJobs = showAllSaved
    ? jobs
    : jobs.filter((j) => j.source === "manual" || j.source === "search");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Manual Apply &amp; 9 Indian Portals</h2>
          <p className="text-sm text-slate-400">
            Search India&apos;s top 9 portals directly or paste any Naukri / LinkedIn job URL or description to audit and draft tailored applications.
          </p>
        </div>
        <label className="inline-flex items-center gap-2 text-xs font-medium text-indigo-300">
          <span>Search Window:</span>
          <select
            value={maxAgeDays}
            onChange={(e) => setMaxAgeDays(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value={7}>Last 7 Days</option>
            <option value={10}>Last 10 Days (Latest)</option>
            <option value={30}>Last 30 Days</option>
          </select>
        </label>
      </div>

      {msg && (
        <div className="rounded-xl border border-teal-500/40 bg-teal-500/10 px-4 py-3 text-sm text-teal-200">
          {msg}
        </div>
      )}
      {err && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {err}
        </div>
      )}

      {/* 9 Indian Job Portals Quick Launcher + Tavily/Serper Search API */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Globe className="w-4 h-4 text-teal-400" />
          9 Indian Portals Discovery (Naukri · LinkedIn · Indeed · Instahyre · Wellfound · Cutshort · Hirist · Foundit · iimjobs)
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {portalLinks.map((p) => (
            <div
              key={p.id}
              className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2.5 text-xs"
            >
              <div>
                <div className="font-semibold text-white">{p.name}</div>
                <div className="text-[11px] text-slate-400">{p.domain}</div>
              </div>
              <div className="flex items-center gap-1.5">
                <a
                  href={p.direct_url}
                  target="_blank"
                  rel="noreferrer"
                  className="rounded-md bg-teal-600 hover:bg-teal-500 px-2.5 py-1 text-[11px] font-medium text-white"
                >
                  Open
                </a>
                <a
                  href={p.google_url}
                  target="_blank"
                  rel="noreferrer"
                  title={`Google site:${p.domain} last ${maxAgeDays} days`}
                  className="rounded-md border border-slate-700 hover:border-teal-500 px-2.5 py-1 text-[11px] text-slate-300"
                >
                  Google
                </a>
              </div>
            </div>
          ))}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 flex flex-wrap items-center gap-3 text-xs">
          <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-teal-300">
            <input
              type="checkbox"
              checked={includePortalsSearch}
              onChange={(e) => {
                const checked = e.target.checked;
                setIncludePortalsSearch(checked);
                localStorage.setItem("ai_job_portals_search", String(checked));
              }}
            />
            Also auto-scrape in Scrape &amp; Rank
          </label>
          <select
            value={searchProvider}
            onChange={(e) => {
              setSearchProvider(e.target.value);
              localStorage.setItem("ai_job_search_provider", e.target.value);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
          >
            <option value="tavily">Tavily Search API (1,000 free/mo)</option>
            <option value="serper">Serper.dev Google API (2,500 free)</option>
          </select>
          <input
            type="password"
            value={searchApiKey}
            onChange={(e) => {
              setSearchApiKey(e.target.value);
              localStorage.setItem("ai_job_search_key", e.target.value);
            }}
            placeholder={
              serverSearchConfigured
                ? "Using server .env key (or paste override)"
                : "Optional: Paste Tavily tvly-... or Serper API key"
            }
            className="flex-1 min-w-[200px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          />
          <button
            type="button"
            disabled={busy}
            onClick={runPortalSearchApi}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-3 py-1.5 text-xs font-semibold text-white"
          >
            <Search className="w-3.5 h-3.5" /> Fetch via Search API
          </button>
        </div>
      </div>

      {/* Import Single Job */}
      <form
        onSubmit={runImport}
        className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <PlusCircle className="w-4 h-4 text-teal-400" />
          Import Single Job (Direct URL or Paste Job Description from Naukri / LinkedIn)
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <input
            type="text"
            placeholder="Job URL (Naukri, LinkedIn, Ashby, Greenhouse...)"
            value={importForm.url}
            onChange={(e) => setImportForm({ ...importForm, url: e.target.value })}
            className="md:col-span-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <input
            type="text"
            placeholder="Role Title (if pasting text)"
            value={importForm.title}
            onChange={(e) => setImportForm({ ...importForm, title: e.target.value })}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <input
            type="text"
            placeholder="Company Name (if pasting)"
            value={importForm.company}
            onChange={(e) => setImportForm({ ...importForm, company: e.target.value })}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <input
            type="text"
            placeholder="Location (optional, e.g. Noida / Remote India)"
            value={importForm.location}
            onChange={(e) => setImportForm({ ...importForm, location: e.target.value })}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <div className="md:col-span-3 text-xs text-slate-400 flex items-center">
            Tip: For login-walled LinkedIn/Naukri links, copy-paste the full job description below for instant Posting Guard &amp; Skill Match scoring.
          </div>
        </div>
        <textarea
          rows={4}
          placeholder="Paste full job description text here (useful for LinkedIn/Naukri login-walled postings)"
          value={importForm.raw_text}
          onChange={(e) => setImportForm({ ...importForm, raw_text: e.target.value })}
          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <div className="flex flex-wrap gap-2">
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg bg-teal-600 hover:bg-teal-500 disabled:opacity-50 px-4 py-2 text-sm font-semibold text-white"
          >
            Import &amp; Run Posting Guard
          </button>
          <button
            type="button"
            disabled={
              busy ||
              (!importForm.url &&
                !importForm.title &&
                !importForm.company &&
                !importForm.location &&
                !importForm.raw_text)
            }
            onClick={() => {
              setImportForm({ url: "", title: "", company: "", location: "", raw_text: "" });
              setErr("");
              setMsg("");
            }}
            className="rounded-lg border border-slate-700 hover:border-slate-500 disabled:opacity-40 px-4 py-2 text-sm font-medium text-slate-300"
          >
            Clear
          </button>
        </div>
      </form>

      {/* Manually Imported & Portal Jobs */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">
            Manually Imported &amp; Portal Jobs ({visibleJobs.length})
          </h3>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setShowAllSaved(false)}
              className={`px-3 py-1 rounded-lg text-xs font-medium border ${
                !showAllSaved
                  ? "bg-teal-600 text-white border-transparent"
                  : "bg-slate-950 text-slate-400 border-slate-800"
              }`}
            >
              Imported &amp; Portal Only
            </button>
            <button
              type="button"
              onClick={() => setShowAllSaved(true)}
              className={`px-3 py-1 rounded-lg text-xs font-medium border ${
                showAllSaved
                  ? "bg-teal-600 text-white border-transparent"
                  : "bg-slate-950 text-slate-400 border-slate-800"
              }`}
            >
              All Saved Jobs ({jobs.length})
            </button>
          </div>
        </div>

        {visibleJobs.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 text-center text-sm text-slate-400">
            No manually imported or portal-fetched jobs yet. Open a portal above or import a URL/JD to see it here.
          </div>
        ) : (
          visibleJobs.map((job) => {
            const expanded = Boolean(expandedIds[job.id]);
            return (
              <div
                key={job.id}
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 space-y-2.5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="text-base font-bold text-white">{job.title}</h4>
                      <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full border border-teal-500/30 bg-teal-500/10 text-teal-300">
                        Skill Match: {job.priority_score ?? 0}/100
                      </span>
                      {job.rank_score !== null && (
                        <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                          Fit: {job.rank_score}/100
                        </span>
                      )}
                    </div>
                    <p className="text-sm text-slate-300 mt-0.5">
                      {job.company} {job.location ? `· ${job.location}` : ""} ·{" "}
                      <span className="text-xs text-slate-400">{job.portal || job.source}</span>
                    </p>
                    <div className="flex flex-wrap items-center gap-3 mt-1 text-xs text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <Calendar className="w-3.5 h-3.5 text-teal-400" />
                        Posted: {job.posted_date || "Date not listed"}
                      </span>
                      <span>Guard: {job.guard_verdict}</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {job.url && (
                      <a
                        href={job.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 hover:border-slate-500 px-3 py-1.5 text-xs text-slate-200"
                      >
                        Apply Link <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    )}
                    <button
                      type="button"
                      onClick={() => onSelectForApply(job)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 px-3 py-1.5 text-xs font-semibold text-white"
                    >
                      <Award className="w-3.5 h-3.5" /> Open in Apply Studio
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteJob(job.id)}
                      className="rounded-lg border border-slate-800 p-1.5 text-slate-400 hover:text-rose-400"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {job.matched_skills?.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {job.matched_skills.map((sk) => (
                      <span
                        key={sk}
                        className="text-[11px] font-medium px-2 py-0.5 rounded-md bg-slate-800 text-slate-200 border border-slate-700"
                      >
                        {sk}
                      </span>
                    ))}
                  </div>
                )}

                {job.cleaned_description && (
                  <div>
                    <button
                      type="button"
                      onClick={() => toggleDetails(job.id)}
                      className="inline-flex items-center gap-1 text-xs font-medium text-teal-400 hover:text-teal-300"
                    >
                      {expanded ? (
                        <>
                          Hide Details <ChevronUp className="w-3.5 h-3.5" />
                        </>
                      ) : (
                        <>
                          View Details <ChevronDown className="w-3.5 h-3.5" />
                        </>
                      )}
                    </button>
                    {expanded && (
                      <div className="mt-2 rounded-xl border border-slate-800 bg-slate-950 p-3 text-xs text-slate-300 whitespace-pre-wrap max-h-60 overflow-y-auto">
                        {job.cleaned_description}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
