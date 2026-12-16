import { useEffect, useState } from "react";
import { Award, ExternalLink, Globe, PlusCircle, Search, Sparkles, Trash2 } from "lucide-react";
import api from "../api/client";

export default function JobsView({ onSelectForApply }) {
  const [jobs, setJobs] = useState([]);
  const [portalLinks, setPortalLinks] = useState([]);
  const [serverSearchConfigured, setServerSearchConfigured] = useState(false);
  const [showPortalsPanel, setShowPortalsPanel] = useState(true);
  const [importForm, setImportForm] = useState({
    url: "",
    title: "",
    company: "",
    location: "",
    raw_text: "",
  });
  const [includeRemoteOk, setIncludeRemoteOk] = useState(false);
  const [includeArbeitnow, setIncludeArbeitnow] = useState(false);
  const [includePortalsSearch, setIncludePortalsSearch] = useState(
    () => localStorage.getItem("ai_job_portals_search") === "true"
  );
  const [searchProvider, setSearchProvider] = useState(
    () => localStorage.getItem("ai_job_search_provider") || "tavily"
  );
  const [searchApiKey, setSearchApiKey] = useState(
    () => localStorage.getItem("ai_job_search_key") || ""
  );
  const [indiaOnly, setIndiaOnly] = useState(true);
  const [maxExpYears, setMaxExpYears] = useState(3);
  const [matchTargetRoles, setMatchTargetRoles] = useState(true);
  const [requirePriorityStack, setRequirePriorityStack] = useState(true);
  const [maxAgeDays, setMaxAgeDays] = useState(10);
  const [filterMode, setFilterMode] = useState("india_or_fit");
  const [searchText, setSearchText] = useState("");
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
      setErr(e.response?.data?.detail || "Failed to load jobs");
    }
  }

  async function loadPortalLinks() {
    try {
      const days = maxAgeDays === "all" ? 30 : Number(maxAgeDays);
      const { data } = await api.get(`/jobs/portal-links?max_age_days=${days}`);
      setPortalLinks(data.links || []);
      setServerSearchConfigured(Boolean(data.server_search_configured));
    } catch {
      // ignore non-critical launcher fetch error
    }
  }

  async function runScrape() {
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.post("/jobs/scrape", {
        include_remoteok: includeRemoteOk,
        include_arbeitnow: includeArbeitnow,
        include_portals_search: includePortalsSearch,
        search_provider: searchProvider,
        search_api_key: searchApiKey.trim(),
        india_only: indiaOnly,
        max_experience_years: maxExpYears === "all" ? null : Number(maxExpYears),
        skip_senior_titles: maxExpYears !== "all",
        match_target_roles: matchTargetRoles,
        require_priority_stack: requirePriorityStack,
        max_age_days: maxAgeDays === "all" ? null : Number(maxAgeDays),
        limit_per_source: 50,
      });
      if (data.errors?.length) {
        setErr(data.errors.join(" | "));
      }
      setMsg(
        `Fetched ${data.fetched_total} listings: ${data.added_count} priority matches added, ` +
          `${data.skipped_foreign || 0} foreign, ${data.skipped_senior || 0} senior, ` +
          `${data.skipped_irrelevant || 0} off-role/CI-CD, ${data.skipped_old || 0} old (>${maxAgeDays}d) skipped, ` +
          `${data.skipped_duplicates} duplicates.`
      );
      await loadJobs();
    } catch (e) {
      setErr(e.response?.data?.detail || "Scrape failed");
    } finally {
      setBusy(false);
    }
  }

  async function runImport(e) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.post("/jobs/import", importForm);
      setMsg(`Imported "${data.title}" (${data.guard_verdict}).`);
      setImportForm({ url: "", title: "", company: "", location: "", raw_text: "" });
      await loadJobs();
    } catch (e2) {
      setErr(e2.response?.data?.detail || "Import failed");
    } finally {
      setBusy(false);
    }
  }

  async function runRank(rerankAll = false) {
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.post("/jobs/rank", { limit: 5, rerank_all: rerankAll });
      if (data.errors?.length) {
        setErr(data.errors.join(" | "));
      }
      setMsg(`Ranked ${data.ranked_count} job(s) against your profile & gates.`);
      await loadJobs();
    } catch (e) {
      setErr(e.response?.data?.detail || "Ranking failed");
    } finally {
      setBusy(false);
    }
  }

  async function deleteJob(id) {
    await api.delete(`/jobs/${id}`);
    await loadJobs();
  }

  async function cleanupExcluded() {
    if (!window.confirm("Remove all jobs marked Excluded (Gate FAIL)?")) return;
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.delete("/jobs/cleanup-excluded");
      setMsg(`Removed ${data.deleted_count} Excluded (Gate FAIL) job(s).`);
      await loadJobs();
    } catch (e) {
      setErr(e.response?.data?.detail || "Cleanup failed");
    } finally {
      setBusy(false);
    }
  }

  async function cleanupSenior() {
    const years = maxExpYears === "all" ? 3 : Number(maxExpYears);
    if (!window.confirm(`Remove unapplied Senior / ${years + 1}+ yrs roles from the list?`)) return;
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.delete(`/jobs/cleanup-senior?max_years=${years}`);
      setMsg(`Removed ${data.deleted_count} Senior / ${years + 1}+ yrs job(s).`);
      await loadJobs();
    } catch (e) {
      setErr(e.response?.data?.detail || "Senior cleanup failed");
    } finally {
      setBusy(false);
    }
  }

  async function cleanupStale() {
    const days = maxAgeDays === "all" ? 10 : Number(maxAgeDays);
    if (
      !window.confirm(
        `Remove unapplied/undrafted jobs older than ${days} days, off-title, or CI/CD/DevOps roles? (Drafted applications are kept safe.)`
      )
    ) {
      return;
    }
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.delete(
        `/jobs/cleanup-stale?max_age_days=${days}&match_target_roles=${matchTargetRoles}&require_priority_stack=${requirePriorityStack}`
      );
      setMsg(`Removed ${data.deleted_count} old (>${days}d) / off-role / CI-CD job(s).`);
      await loadJobs();
    } catch (e) {
      setErr(e.response?.data?.detail || "Stale cleanup failed");
    } finally {
      setBusy(false);
    }
  }

  const indiaTerms = [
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
    "pune",
    "chennai",
  ];

  const visibleJobs = jobs.filter((job) => {
    const loc = (job.location || "").toLowerCase();
    const isExcluded = (job.rank_verdict || "").includes("Excluded");
    const isIndia = indiaTerms.some((t) => loc.includes(t)) || loc === "remote";

    if (filterMode === "india_or_fit" && isExcluded && !isIndia) return false;
    if (filterMode === "hide_excluded" && isExcluded) return false;
    if (filterMode === "india_only" && !isIndia) return false;
    if (filterMode === "unranked" && job.status !== "new") return false;

    if (searchText.trim()) {
      const q = searchText.trim().toLowerCase();
      const hay = `${job.title} ${job.company} ${job.location} ${(job.matched_skills || []).join(" ")}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  function badgeColor(verdict) {
    if (!verdict) return "bg-slate-800 text-slate-300";
    if (verdict.includes("Strong")) return "bg-emerald-500/20 text-emerald-300 border-emerald-500/40";
    if (verdict.includes("Good")) return "bg-teal-500/20 text-teal-300 border-teal-500/40";
    if (verdict.includes("Moderate")) return "bg-amber-500/20 text-amber-300 border-amber-500/40";
    return "bg-rose-500/20 text-rose-300 border-rose-500/40";
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Job Discovery & Ranker</h2>
          <p className="text-sm text-slate-400">
            Scrape ATS boards (Ashby, Greenhouse, Lever, Zoho, Keka, Workable, Recruitee, SmartRecruiters) + 9 Indian Portals, prioritizing Python / AI-ML / Backend / SQL / PostgreSQL / MongoDB.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={runScrape}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-500 disabled:opacity-50 px-4 py-2 text-sm font-semibold text-white"
          >
            <Search className="w-4 h-4" /> Scrape Free Boards
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => runRank(false)}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-2 text-sm font-semibold text-white"
          >
            <Sparkles className="w-4 h-4" /> {busy ? "Ranking..." : "Rank Next 5 Jobs"}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4 text-xs text-slate-300">
        <div className="flex flex-wrap items-center gap-6">
          <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-teal-300">
            <input
              type="checkbox"
              checked={indiaOnly}
              onChange={(e) => setIndiaOnly(e.target.checked)}
            />
            India &amp; Preferred Cities Only
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-teal-300">
            <input
              type="checkbox"
              checked={matchTargetRoles}
              onChange={(e) => setMatchTargetRoles(e.target.checked)}
            />
            Match Target Titles Only
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-teal-300">
            <input
              type="checkbox"
              checked={requirePriorityStack}
              onChange={(e) => setRequirePriorityStack(e.target.checked)}
            />
            Python / AI-ML / Backend Only (Skip CI/CD &amp; DevOps)
          </label>
          <label className="inline-flex items-center gap-2 font-medium text-indigo-300">
            <span>Posted Within:</span>
            <select
              value={maxAgeDays}
              onChange={(e) =>
                setMaxAgeDays(e.target.value === "all" ? "all" : Number(e.target.value))
              }
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
            >
              <option value={7}>Last 7 Days</option>
              <option value={10}>Last 10 Days (Latest)</option>
              <option value={30}>Last 30 Days</option>
              <option value="all">Any Date</option>
            </select>
          </label>
          <label className="inline-flex items-center gap-2 font-medium text-indigo-300">
            <span>Max Experience:</span>
            <select
              value={maxExpYears}
              onChange={(e) =>
                setMaxExpYears(e.target.value === "all" ? "all" : Number(e.target.value))
              }
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
            >
              <option value={2}>0–2 Years (Entry / Junior)</option>
              <option value={3}>0–3 Years (Junior / 1–2 Yrs+)</option>
              <option value={5}>0–5 Years (Mid-Level)</option>
              <option value="all">All Experience Levels</option>
            </select>
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeRemoteOk}
              onChange={(e) => setIncludeRemoteOk(e.target.checked)}
            />
            Include RemoteOK Free API
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeArbeitnow}
              onChange={(e) => setIncludeArbeitnow(e.target.checked)}
            />
            Include Arbeitnow Free API
          </label>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={cleanupStale}
            className="rounded-lg border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 px-3 py-1.5 text-xs font-medium text-sky-300"
          >
            Remove Old (&gt;10d) &amp; Off-Title
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={cleanupSenior}
            className="rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 px-3 py-1.5 text-xs font-medium text-amber-300"
          >
            Remove Senior / 4+ Yrs Roles
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={cleanupExcluded}
            className="rounded-lg border border-rose-500/40 bg-rose-500/10 hover:bg-rose-500/20 px-3 py-1.5 text-xs font-medium text-rose-300"
          >
            Remove All Excluded (Gate FAIL)
          </button>
        </div>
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
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Globe className="w-4 h-4 text-teal-400" />
            9 Indian Portals Discovery (Naukri · LinkedIn · Indeed · Instahyre · Wellfound · Cutshort · Hirist · Foundit · iimjobs)
          </div>
          <button
            type="button"
            onClick={() => setShowPortalsPanel((v) => !v)}
            className="text-xs text-teal-400 hover:text-teal-300 font-medium"
          >
            {showPortalsPanel ? "Hide Panel" : "Show 9 Portals"}
          </button>
        </div>

        {showPortalsPanel && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {portalLinks.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs"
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
                      className="rounded-md bg-teal-600 hover:bg-teal-500 px-2 py-1 text-[11px] font-medium text-white"
                    >
                      Open
                    </a>
                    <a
                      href={p.google_url}
                      target="_blank"
                      rel="noreferrer"
                      title={`Google site:${p.domain} last ${maxAgeDays === "all" ? 30 : maxAgeDays} days`}
                      className="rounded-md border border-slate-700 hover:border-teal-500 px-2 py-1 text-[11px] text-slate-300"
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
                Auto-Scrape 9 Portals via Search API on &quot;Scrape Free Boards&quot;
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
                className="flex-1 min-w-[220px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-1 text-xs text-white"
              />
            </div>
          </div>
        )}
      </div>

      {/* Import Single URL or Paste JD */}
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
            placeholder="Job URL (Ashby, Greenhouse, Careers)"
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
        <textarea
          rows={2}
          placeholder="Optional: Paste full job description text here (useful for LinkedIn/Naukri login-walled postings)"
          value={importForm.raw_text}
          onChange={(e) => setImportForm({ ...importForm, raw_text: e.target.value })}
          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <div className="flex flex-wrap gap-2">
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg border border-slate-700 hover:border-teal-500 px-4 py-1.5 text-sm font-medium text-slate-200"
          >
            Import &amp; Run Posting Guard
          </button>
          <button
            type="button"
            disabled={busy || (!importForm.url && !importForm.title && !importForm.company && !importForm.raw_text)}
            onClick={() => {
              setImportForm({ url: "", title: "", company: "", location: "", raw_text: "" });
              setErr("");
              setMsg("");
            }}
            className="rounded-lg border border-slate-800 hover:border-slate-600 disabled:opacity-40 px-4 py-1.5 text-sm font-medium text-slate-400 hover:text-slate-200"
          >
            Clear
          </button>
        </div>
      </form>

      {/* Filter & City Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/50 p-3">
        <div className="flex flex-wrap gap-2">
          {[
            ["india_or_fit", "India & Shortlist"],
            ["india_only", "India / Cities Only"],
            ["hide_excluded", "Hide Excluded"],
            ["unranked", "Unranked Only"],
            ["all", `All (${jobs.length})`],
          ].map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setFilterMode(id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                filterMode === id
                  ? "bg-teal-600 text-white"
                  : "bg-slate-950 text-slate-300 hover:text-white border border-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <input
          type="text"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          placeholder="Filter by city or role (e.g. Noida, Hyderabad, Mumbai, Python)..."
          className="w-full md:w-80 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
        />
      </div>

      {/* Ranked & Scraped Jobs List */}
      <div className="space-y-3">
        {visibleJobs.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
            No matching jobs for this filter. Click <strong>Scrape Free Boards</strong>, switch filter to{" "}
            <strong>All</strong>, or import a job URL/JD above.
          </div>
        ) : (
          visibleJobs.map((job) => (
            <div
              key={job.id}
              className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 flex flex-col gap-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-bold text-white">{job.title}</h3>
                    {job.rank_score !== null && (
                      <span
                        className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${badgeColor(
                          job.rank_verdict
                        )}`}
                      >
                        {job.rank_score}/100 · {job.rank_verdict}
                      </span>
                    )}
                    {job.status === "new" && (
                      <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                        Unranked
                      </span>
                    )}
                    {job.priority_score > 0 && (
                      <span className="text-[11px] font-medium px-2 py-0.5 rounded-full border border-teal-500/30 bg-teal-500/10 text-teal-300">
                        Stack Match: {job.priority_score}
                      </span>
                    )}
                  </div>
                  <p className="text-sm text-slate-300 mt-0.5">
                    {job.company} {job.location ? `· ${job.location}` : ""} ·{" "}
                    <span className="text-xs text-slate-400">{job.portal}</span>
                  </p>
                  {job.matched_skills?.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-2">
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

              {(job.strengths?.length > 0 || job.gaps?.length > 0) && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs pt-2 border-t border-slate-800/80">
                  <div>
                    <span className="font-semibold text-teal-400">Strengths:</span>
                    <ul className="list-disc list-inside text-slate-300 mt-1 space-y-0.5">
                      {(job.strengths || []).map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <span className="font-semibold text-amber-400">Honest Gaps:</span>
                    <ul className="list-disc list-inside text-slate-300 mt-1 space-y-0.5">
                      {(job.gaps || []).map((g, i) => (
                        <li key={i}>{g}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}

              <div className="flex flex-wrap gap-3 text-[11px] text-slate-400">
                <span>Guard: {job.guard_verdict}</span>
                {job.posted_date && <span>Posted: {job.posted_date}</span>}
                {job.eligibility_gate && <span>Eligibility: {job.eligibility_gate}</span>}
                {job.language_gate && <span>Language: {job.language_gate}</span>}
                {job.location_verdict && <span>Location: {job.location_verdict}</span>}
                {job.eligibility_note && <span>Note: {job.eligibility_note}</span>}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
