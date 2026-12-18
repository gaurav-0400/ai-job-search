import { useEffect, useState } from "react";
import { BarChart3, Briefcase, FileCheck2, Globe, Loader2, LogOut, Palette, Search, Settings, Sparkles } from "lucide-react";
import api from "./api/client";

const LOADING_WISHES = [
  "Wishing you good luck on your job search!",
  "Please wait, processing... Waking up your AI workspace.",
  "Warming up ATS boards & resume tools...",
  "Every great application brings you one step closer!",
];
const IS_REMOTE_PROD = Boolean(import.meta.env.VITE_API_URL);
import ApplyStudioView from "./components/ApplyStudioView";
import AuthView from "./components/AuthView";
import JobsView from "./components/JobsView";
import ManualApplyView from "./components/ManualApplyView";
import SetupView from "./components/SetupView";
import TrackerView from "./components/TrackerView";

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [waitSeconds, setWaitSeconds] = useState(0);
  const [backendError, setBackendError] = useState("");
  const [page, setPage] = useState("setup");
  const [selectedJob, setSelectedJob] = useState(null);
  const [theme, setTheme] = useState(() => localStorage.getItem("ai_job_theme") || "light");

  function switchTheme(nextTheme) {
    setTheme(nextTheme);
    localStorage.setItem("ai_job_theme", nextTheme);
    document.documentElement.setAttribute("data-theme", nextTheme);
  }

  function loadSession() {
    const token = localStorage.getItem("ai_job_search_token");
    if (!token) {
      setCheckingAuth(false);
      setBackendError("");
      return;
    }
    setCheckingAuth(true);
    setWaitSeconds(0);
    setBackendError("");
    api
      .get("/auth/me", { timeout: IS_REMOTE_PROD ? 65000 : 12000 })
      .then(({ data }) => setUser(data))
      .catch((err) => {
        if (err.response?.status === 401 || err.response?.status === 403) {
          localStorage.removeItem("ai_job_search_token");
        } else {
          setBackendError(
            IS_REMOTE_PROD
              ? "Server is taking longer than usual to wake up. Please click Retry Connection in a moment."
              : "Backend API (port 8000) is not responding. Start uvicorn in your backend terminal and click Retry."
          );
        }
      })
      .finally(() => setCheckingAuth(false));
  }

  useEffect(() => {
    loadSession();
  }, []);

  useEffect(() => {
    if (!checkingAuth) return undefined;
    const id = setInterval(() => setWaitSeconds((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [checkingAuth]);

  function handleLogout() {
    localStorage.removeItem("ai_job_search_token");
    setUser(null);
  }

  if (checkingAuth) {
    const wish = LOADING_WISHES[Math.floor(waitSeconds / 4) % LOADING_WISHES.length];
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 px-4">
        <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/90 p-8 text-center space-y-4 shadow-xl">
          <div className="mx-auto relative h-14 w-14 rounded-2xl bg-teal-500/20 border border-teal-500/40 flex items-center justify-center text-teal-400">
            <Briefcase className="w-7 h-7" />
            <Loader2 className="w-5 h-5 animate-spin absolute -bottom-1.5 -right-1.5 text-teal-400 bg-slate-900/90 rounded-full p-0.5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Please wait, processing...</h2>
            <p className="text-sm text-teal-400 font-medium mt-1 flex items-center justify-center gap-1.5">
              <Sparkles className="w-4 h-4 shrink-0" />
              <span>{wish}</span>
            </p>
          </div>
          <p className="text-xs text-slate-400">
            {waitSeconds >= 3
              ? `Connecting to server (${waitSeconds}s) — free cloud servers take ~30–50s to wake up.`
              : "Loading your Ai-Job_Search workspace..."}
          </p>
        </div>
      </div>
    );
  }

  if (backendError) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-slate-950 text-slate-200 px-4 text-center space-y-4">
        <div className="max-w-md rounded-2xl border border-rose-500/40 bg-rose-500/10 p-6 space-y-3">
          <div className="text-base font-semibold text-rose-300">Backend Connection Timed Out</div>
          <p className="text-xs text-slate-300">{backendError}</p>
          <div className="flex justify-center gap-3 pt-1">
            <button
              type="button"
              onClick={loadSession}
              className="rounded-lg bg-teal-600 hover:bg-teal-500 px-4 py-2 text-xs font-semibold text-white"
            >
              Retry Connection
            </button>
            <button
              type="button"
              onClick={() => {
                handleLogout();
                setBackendError("");
              }}
              className="rounded-lg border border-slate-700 hover:border-slate-500 px-4 py-2 text-xs text-slate-300"
            >
              Sign Out
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthView onAuthSuccess={(u) => setUser(u)} />;
  }

  const navItems = [
    { id: "setup", label: "Setup & LLM Key", icon: Settings },
    { id: "jobs", label: "Scrape & Rank", icon: Search },
    { id: "manual", label: "Manual Apply", icon: Globe },
    { id: "apply", label: "Apply Studio", icon: FileCheck2 },
    { id: "tracker", label: "Tracker & Prep", icon: BarChart3 },
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col md:flex-row">
      <aside className="w-full md:w-64 border-b md:border-b-0 md:border-r border-slate-800 bg-slate-900/60 p-5 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-2.5 mb-8">
            <div className="h-9 w-9 rounded-lg bg-teal-500/20 border border-teal-500/40 flex items-center justify-center text-teal-400">
              <Briefcase className="w-5 h-5" />
            </div>
            <div>
              <div className="font-bold text-white leading-tight">Ai-Job_Search</div>
              <div className="text-[11px] text-slate-400">{user.llm_provider} · {user.llm_model.slice(0, 18)}</div>
            </div>
          </div>

          <nav className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = page === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setPage(item.id)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                    active
                      ? "bg-teal-600/20 text-teal-300 border border-teal-500/30"
                      : "text-slate-400 hover:text-white hover:bg-slate-800/60"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {item.label}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="pt-6 mt-6 border-t border-slate-800 space-y-3 text-xs">
          <div>
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-slate-400 mb-1.5">
              <Palette className="w-3.5 h-3.5" /> UI Theme
            </div>
            <div className="grid grid-cols-3 gap-1">
              {[
                ["light", "Light"],
                ["warm", "Warm"],
                ["dusk", "Dusk"],
              ].map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => switchTheme(id)}
                  className={`py-1 px-2 rounded-md text-[11px] font-medium transition border ${
                    theme === id
                      ? "bg-teal-600 text-white border-transparent"
                      : "bg-slate-950 text-slate-400 hover:text-white border-slate-800"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="flex items-center justify-between pt-2 border-t border-slate-800">
            <div className="truncate pr-2">
              <div className="font-medium text-white truncate">{user.full_name}</div>
              <div className="text-slate-400 truncate">{user.email}</div>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              className="p-2 rounded-lg border border-slate-800 text-slate-400 hover:text-rose-400"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      <main className="flex-1 p-6 md:p-8 max-w-6xl w-full mx-auto">
        {page === "setup" && <SetupView user={user} onUserUpdated={setUser} />}
        {page === "jobs" && (
          <JobsView
            onSelectForApply={(job) => {
              setSelectedJob(job);
              setPage("apply");
            }}
          />
        )}
        {page === "manual" && (
          <ManualApplyView
            onSelectForApply={(job) => {
              setSelectedJob(job);
              setPage("apply");
            }}
          />
        )}
        {page === "apply" && <ApplyStudioView selectedJob={selectedJob} />}
        {page === "tracker" && <TrackerView />}
      </main>
    </div>
  );
}
