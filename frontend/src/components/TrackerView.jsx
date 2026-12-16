import { useEffect, useState } from "react";
import { BarChart3, MessageSquare, Sparkles } from "lucide-react";
import api from "../api/client";

const STATUSES = ["drafted", "applied", "interview", "offer", "rejected", "no_response", "offer_declined"];

export default function TrackerView() {
  const [apps, setApps] = useState([]);
  const [summary, setSummary] = useState(null);
  const [activePrepApp, setActivePrepApp] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    loadData();
  }, []);

  async function loadData() {
    try {
      const [aRes, sRes] = await Promise.all([
        api.get("/applications"),
        api.get("/applications/analytics/summary"),
      ]);
      setApps(aRes.data);
      setSummary(sRes.data);
    } catch (e) {
      setErr(e.response?.data?.detail || "Failed to load tracker");
    }
  }

  async function updateStatus(appId, status) {
    setErr("");
    try {
      await api.patch(`/applications/${appId}/outcome`, { status });
      await loadData();
    } catch (e) {
      setErr(e.response?.data?.detail || "Status update failed");
    }
  }

  async function genInterviewPrep(appId) {
    setBusy(true);
    setErr("");
    try {
      const { data } = await api.post(`/applications/${appId}/interview-prep`, {
        stage: "Technical + Behavioral",
      });
      setActivePrepApp(data);
      await loadData();
    } catch (e) {
      setErr(e.response?.data?.detail || "Interview prep failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Outcome Tracker & Interview Prep</h2>
        <p className="text-sm text-slate-400">
          Track application funnel stages and generate STAR-grounded interview prep packs.
        </p>
      </div>

      {err && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {err}
        </div>
      )}

      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="text-xs text-slate-400">Scraped Jobs</div>
            <div className="text-2xl font-bold text-white mt-1">{summary.total_jobs}</div>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="text-xs text-slate-400">Ranked Jobs</div>
            <div className="text-2xl font-bold text-teal-400 mt-1">{summary.ranked_jobs}</div>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="text-xs text-slate-400">Applications</div>
            <div className="text-2xl font-bold text-indigo-400 mt-1">{summary.total_applications}</div>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="text-xs text-slate-400 flex items-center gap-1">
              <BarChart3 className="w-3.5 h-3.5" /> Avg Fit Score
            </div>
            <div className="text-2xl font-bold text-white mt-1">{summary.avg_fit_score}/100</div>
          </div>
        </div>
      )}

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 overflow-hidden">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-950 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Role & Company</th>
              <th className="px-4 py-3">Fit Score</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Interview Prep</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {apps.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-slate-400">
                  No applications drafted yet. Open any job in Apply Studio first.
                </td>
              </tr>
            ) : (
              apps.map((a) => (
                <tr key={a.id} className="hover:bg-slate-950/50">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-white">{a.job?.title || "Role"}</div>
                    <div className="text-xs text-slate-400">{a.job?.company || ""}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className="font-semibold text-teal-400">{a.fit_score ?? "--"}/100</span>
                    <div className="text-xs text-slate-400">{a.fit_verdict}</div>
                  </td>
                  <td className="px-4 py-3">
                    <select
                      value={a.status}
                      onChange={(e) => updateStatus(a.id, e.target.value)}
                      className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
                    >
                      {STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => genInterviewPrep(a.id)}
                        className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-3 py-1 text-xs font-medium text-white"
                      >
                        <Sparkles className="w-3.5 h-3.5" /> Generate Prep
                      </button>
                      {a.interview_prep?.elevator_pitch && (
                        <button
                          type="button"
                          onClick={() => setActivePrepApp(a)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200"
                        >
                          <MessageSquare className="w-3.5 h-3.5" /> View
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {activePrepApp?.interview_prep?.elevator_pitch && (
        <div className="rounded-2xl border border-indigo-500/40 bg-slate-900/90 p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-bold text-white">
              Interview Prep: {activePrepApp.job?.title} @ {activePrepApp.job?.company}
            </h3>
            <button
              type="button"
              onClick={() => setActivePrepApp(null)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Close
            </button>
          </div>
          <div className="rounded-xl bg-slate-950 p-4 border border-slate-800">
            <div className="text-xs font-semibold text-teal-400 mb-1">Elevator Pitch</div>
            <p className="text-sm text-slate-200">{activePrepApp.interview_prep.elevator_pitch}</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(activePrepApp.interview_prep.star_stories || []).map((st, idx) => (
              <div key={idx} className="rounded-xl bg-slate-950 p-4 border border-slate-800 text-xs space-y-1">
                <div className="font-bold text-white text-sm">{st.title}</div>
                <div><span className="text-teal-400">S:</span> {st.situation}</div>
                <div><span className="text-teal-400">T:</span> {st.task}</div>
                <div><span className="text-teal-400">A:</span> {st.action}</div>
                <div><span className="text-teal-400">R:</span> {st.result}</div>
              </div>
            ))}
          </div>
          {(activePrepApp.interview_prep.gap_bridge_answers || []).length > 0 && (
            <div className="rounded-xl bg-slate-950 p-4 border border-slate-800 text-xs space-y-2">
              <div className="font-semibold text-amber-400">Honest Gap-Bridge Answers</div>
              {activePrepApp.interview_prep.gap_bridge_answers.map((gb, i) => (
                <div key={i}>
                  <span className="font-semibold text-white">{gb.gap}:</span>{" "}
                  <span className="text-slate-300">{gb.honest_bridge}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
