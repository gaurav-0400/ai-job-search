import { useEffect, useState } from "react";
import { CheckCircle2, Copy, Download, FileText, ShieldAlert, Sparkles, Trash2 } from "lucide-react";
import api, { downloadProtectedPdf } from "../api/client";

export default function ApplyStudioView({ selectedJob, onApplicationUpdated }) {
  const [jobs, setJobs] = useState([]);
  const [jobId, setJobId] = useState(selectedJob?.id || "");
  const [appData, setAppData] = useState(null);
  const [compilePdf, setCompilePdf] = useState(true);
  const [tab, setTab] = useState("overview");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    loadJobsAndExisting();
  }, [selectedJob]);

  async function loadJobsAndExisting() {
    try {
      const [jRes, aRes] = await Promise.all([api.get("/jobs"), api.get("/applications")]);
      setJobs(jRes.data);
      const targetId = selectedJob?.id || jobId || jRes.data[0]?.id || "";
      setJobId(targetId);
      const existing = aRes.data.find((a) => a.job_id === targetId);
      setAppData(existing || null);
    } catch (e) {
      setErr(e.response?.data?.detail || "Failed to load Apply Studio");
    }
  }

  async function handleSelectJob(id) {
    setJobId(id);
    setErr("");
    setMsg("");
    const { data } = await api.get("/applications");
    setAppData(data.find((a) => a.job_id === id) || null);
  }

  async function runEvaluate() {
    if (!jobId) return;
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.post("/applications/evaluate", { job_id: jobId });
      setAppData(data);
      setMsg(`Evaluation complete: ${data.fit_score}/100 (${data.fit_verdict}).`);
      onApplicationUpdated?.();
    } catch (e) {
      setErr(e.response?.data?.detail || "Evaluation failed");
    } finally {
      setBusy(false);
    }
  }

  async function removeDraft() {
    if (!appData?.id) return;
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      await api.delete(`/applications/${appData.id}`);
      setAppData(null);
      setMsg("Draft removed. You can re-draft or choose another job.");
      onApplicationUpdated?.();
    } catch (e) {
      setErr(e.response?.data?.detail || "Failed to remove draft");
    } finally {
      setBusy(false);
    }
  }

  async function runDraft() {
    if (!jobId) return;
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const { data } = await api.post("/applications/draft", {
        job_id: jobId,
        compile_pdf: compilePdf,
        include_form_answers: true,
      });
      setAppData(data);
      setMsg("Drafter + Reviewer + PDF/ATS pipeline finished!");
      onApplicationUpdated?.();
    } catch (e) {
      setErr(e.response?.data?.detail || e.message || "Drafting failed");
    } finally {
      setBusy(false);
    }
  }

  async function removeDraft() {
    if (!appData?.id) return;
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      await api.delete(`/applications/${appData.id}`);
      setAppData(null);
      setMsg("Draft removed. You can re-draft or choose another job.");
      onApplicationUpdated?.();
    } catch (e) {
      setErr(e.response?.data?.detail || "Failed to remove draft");
    } finally {
      setBusy(false);
    }
  }

  function copyText(text) {
    navigator.clipboard.writeText(text || "");
    setMsg("Copied to clipboard!");
  }

  const activeJob = jobs.find((j) => j.id === jobId);
  const atsCompile = appData?.ats_report?.compile || {};
  const atsVerif = appData?.ats_report?.cv_verification || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Apply Studio (Drafter + Reviewer + ATS)</h2>
          <p className="text-sm text-slate-400">
            Evaluate deep fit, generate grounded CV & Cover Letter LaTeX/PDFs, and verify ATS parseability.
          </p>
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

      {/* Job Selector & Actions */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
          <div className="md:col-span-2">
            <label className="block text-xs text-slate-400 mb-1">Select Target Job</label>
            <select
              value={jobId}
              onChange={(e) => handleSelectJob(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              <option value="">-- Choose a scraped/imported job --</option>
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.rank_score !== null ? `[${j.rank_score}] ` : ""}
                  {j.title} — {j.company}
                </option>
              ))}
            </select>
          </div>
          <label className="inline-flex items-center gap-2 text-xs text-slate-300 pb-2 cursor-pointer">
            <input
              type="checkbox"
              checked={compilePdf}
              onChange={(e) => setCompilePdf(e.target.checked)}
            />
            Compile LaTeX PDFs (`lualatex` / `xelatex`)
          </label>
        </div>

        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            disabled={!jobId || busy}
            onClick={runEvaluate}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700 hover:border-teal-500 disabled:opacity-50 px-4 py-2 text-sm font-medium text-white"
          >
            <CheckCircle2 className="w-4 h-4 text-teal-400" /> 1. Deep Evaluate Fit
          </button>
          <button
            type="button"
            disabled={!jobId || busy}
            onClick={runDraft}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-500 disabled:opacity-50 px-4 py-2 text-sm font-semibold text-white"
          >
            <Sparkles className="w-4 h-4" /> 2. Draft, Review & Compile PDFs
          </button>

          {appData?.cv_pdf_path && (
            <button
              type="button"
              onClick={() =>
                downloadProtectedPdf(
                  `/applications/${appData.id}/cv.pdf`,
                  `${activeJob?.company || "cv"}_tailored_cv.pdf`
                )
              }
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-sm font-semibold text-white"
            >
              <Download className="w-4 h-4" /> Download CV PDF
            </button>
          )}
          {appData?.cover_letter_pdf_path && (
            <button
              type="button"
              onClick={() =>
                downloadProtectedPdf(
                  `/applications/${appData.id}/cover.pdf`,
                  `${activeJob?.company || "cover"}_cover_letter.pdf`
                )
              }
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-sm font-semibold text-white"
            >
              <Download className="w-4 h-4" /> Download Cover Letter PDF
            </button>
          )}
          {appData?.id && (
            <button
              type="button"
              disabled={busy}
              onClick={removeDraft}
              className="inline-flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 hover:bg-rose-500/20 disabled:opacity-50 px-4 py-2 text-sm font-medium text-rose-300"
            >
              <Trash2 className="w-4 h-4" /> Remove This Draft
            </button>
          )}
        </div>
      </div>

      {/* Results Workspace */}
      {appData && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-5">
          <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
            {[
              ["overview", "Fit & ATS Audit"],
              ["forms", "Portal Form Answers"],
              ["cv_tex", "CV LaTeX"],
              ["cl_tex", "Cover Letter LaTeX"],
            ].map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  tab === key ? "bg-teal-600 text-white" : "text-slate-400 hover:text-white bg-slate-950"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {tab === "overview" && (
            <div className="space-y-5 text-sm">
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
                <div className="rounded-xl bg-slate-950 border border-slate-800 p-3">
                  <div className="text-xs text-slate-400">Overall Fit</div>
                  <div className="text-xl font-bold text-teal-400">
                    {appData.fit_score ?? "--"}/100
                  </div>
                  <div className="text-xs text-slate-300">{appData.fit_verdict}</div>
                </div>
                {Object.entries(appData.evaluation_report?.scores || {}).map(([k, v]) => (
                  <div key={k} className="rounded-xl bg-slate-950 border border-slate-800 p-3">
                    <div className="text-xs text-slate-400 capitalize">{k}</div>
                    <div className="text-xl font-bold text-white">{v}/100</div>
                  </div>
                ))}
              </div>

              {appData.evaluation_report?.recommendation && (
                <p className="text-slate-300">{appData.evaluation_report.recommendation}</p>
              )}

              {/* ATS & Compile Verification */}
              {appData.ats_report?.compile && (
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 space-y-3">
                  <h4 className="font-semibold text-white flex items-center gap-2">
                    <FileText className="w-4 h-4 text-teal-400" />
                    Compile & ATS Verification
                  </h4>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                    <div>CV Compiled: {atsCompile.cv_compiled ? "✅ Yes" : `❌ ${atsCompile.cv_error || "No"}`}</div>
                    <div>Cover Compiled: {atsCompile.cover_compiled ? "✅ Yes" : `❌ ${atsCompile.cover_error || "No"}`}</div>
                    <div>CV Pages: {atsVerif.pages ?? "--"} {atsVerif.page_budget_ok ? "(2-page OK)" : ""}</div>
                    <div>ASCII Dates: {atsVerif.ascii_dates_ok ? "✅ Clean" : "⚠️ Check"}</div>
                  </div>

                  {atsVerif.keyword_coverage?.length > 0 && (
                    <div className="pt-2">
                      <div className="text-xs font-semibold text-slate-300 mb-2">ATS Keyword Coverage</div>
                      <div className="flex flex-wrap gap-2">
                        {atsVerif.keyword_coverage.map((kw, i) => (
                          <span
                            key={i}
                            className={`text-xs px-2 py-1 rounded border ${
                              kw.covered
                                ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                                : "bg-amber-500/10 border-amber-500/30 text-amber-300"
                            }`}
                          >
                            {kw.covered ? "✓" : "✗"} {kw.keyword} ({kw.priority})
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Reviewer Grounding & Echo Traps */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
                  <h4 className="font-semibold text-white mb-2">Reviewer Grounding Audit</h4>
                  {(appData.reviewer_feedback?.grounding_issues || []).length === 0 ? (
                    <p className="text-xs text-emerald-400">All claims verified against profile (0 issues).</p>
                  ) : (
                    <ul className="list-disc list-inside text-xs text-amber-300 space-y-1">
                      {appData.reviewer_feedback.grounding_issues.map((g, i) => (
                        <li key={i}>{g}</li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
                  <h4 className="font-semibold text-white mb-2 flex items-center gap-1.5">
                    <ShieldAlert className="w-4 h-4 text-amber-400" /> Echo Traps Flagged
                  </h4>
                  {(appData.echo_traps || []).length === 0 ? (
                    <p className="text-xs text-emerald-400">No 5+ word phrase lifts or voice echoes detected.</p>
                  ) : (
                    <ul className="text-xs text-slate-300 space-y-2">
                      {appData.echo_traps.map((t, i) => (
                        <li key={i} className="border-b border-slate-800 pb-1">
                          <div><span className="text-rose-300">Draft:</span> {t.draft_text}</div>
                          <div><span className="text-teal-300">Rewrite:</span> {t.suggested_rewrite}</div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          )}

          {tab === "forms" && (
            <div className="space-y-4">
              {Object.entries(appData.form_answers || {}).map(([field, val]) => (
                <div key={field} className="rounded-xl border border-slate-800 bg-slate-950 p-4">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-semibold uppercase tracking-wide text-teal-400">
                      {field.replace(/_/g, " ")}
                    </span>
                    <button
                      type="button"
                      onClick={() => copyText(val)}
                      className="inline-flex items-center gap-1 text-xs text-slate-300 hover:text-white"
                    >
                      <Copy className="w-3.5 h-3.5" /> Copy
                    </button>
                  </div>
                  <p className="text-sm text-slate-200 whitespace-pre-wrap">{val}</p>
                </div>
              ))}
            </div>
          )}

          {tab === "cv_tex" && (
            <div className="space-y-2">
              <button
                type="button"
                onClick={() => copyText(appData.cv_latex)}
                className="inline-flex items-center gap-1 text-xs text-teal-400"
              >
                <Copy className="w-3.5 h-3.5" /> Copy CV LaTeX
              </button>
              <pre className="rounded-xl bg-slate-950 border border-slate-800 p-4 text-xs text-slate-300 overflow-x-auto max-h-[500px]">
                {appData.cv_latex || "Not drafted yet."}
              </pre>
            </div>
          )}

          {tab === "cl_tex" && (
            <div className="space-y-2">
              <button
                type="button"
                onClick={() => copyText(appData.cover_letter_latex)}
                className="inline-flex items-center gap-1 text-xs text-teal-400"
              >
                <Copy className="w-3.5 h-3.5" /> Copy Cover Letter LaTeX
              </button>
              <pre className="rounded-xl bg-slate-950 border border-slate-800 p-4 text-xs text-slate-300 overflow-x-auto max-h-[500px]">
                {appData.cover_letter_latex || "Not drafted yet."}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
