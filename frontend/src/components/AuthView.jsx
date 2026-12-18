import { useEffect, useState } from "react";
import { Briefcase, Loader2, Sparkles } from "lucide-react";
import api, { formatApiError } from "../api/client";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export default function AuthView({ onAuthSuccess }) {
  const [mode, setMode] = useState("login"); // login | register | forgot | reset
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [resetCode, setResetCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    // Pre-warm sleeping cloud backend while user types credentials
    api.get("/health", { timeout: 65000 }).catch(() => {});
  }, []);

  function switchMode(next) {
    setMode(next);
    setError("");
    setNotice("");
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setNotice("");

    const cleanEmail = email.trim();
    if (!EMAIL_RE.test(cleanEmail)) {
      setError("Please enter a valid email address (e.g. name@example.com).");
      return;
    }

    setLoading(true);
    try {
      if (mode === "forgot") {
        const { data } = await api.post("/auth/forgot-password", { email: cleanEmail });
        setNotice(data.message);
        setMode("reset");
      } else if (mode === "reset") {
        const { data } = await api.post("/auth/reset-password", {
          email: cleanEmail,
          code: resetCode.trim(),
          new_password: newPassword,
        });
        setResetCode("");
        setNewPassword("");
        setPassword("");
        setMode("login");
        setNotice(data.message);
      } else {
        const endpoint = mode === "register" ? "/auth/register" : "/auth/login";
        const payload =
          mode === "register" ? { email, full_name: fullName, password } : { email, password };
        const { data } = await api.post(endpoint, payload);
        localStorage.setItem("ai_job_search_token", data.access_token);
        onAuthSuccess(data.user);
      }
    } catch (err) {
      setError(formatApiError(err, "Request failed"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/90 p-8 shadow-2xl">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-11 w-11 rounded-xl bg-teal-500/20 border border-teal-500/40 flex items-center justify-center text-teal-400">
            <Briefcase className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-white">Ai-Job_Search</h1>
            <p className="text-xs text-slate-400">AI Job Search &amp; Application Assistant</p>
          </div>
        </div>

        {(mode === "login" || mode === "register") ? (
          <div className="grid grid-cols-2 gap-2 p-1 rounded-lg bg-slate-950 border border-slate-800 mb-6">
            <button
              type="button"
              onClick={() => switchMode("login")}
              className={`py-2 text-sm font-medium rounded-md transition ${
                mode === "login" ? "bg-teal-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode("register")}
              className={`py-2 text-sm font-medium rounded-md transition ${
                mode === "register" ? "bg-teal-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Create Account
            </button>
          </div>
        ) : (
          <div className="mb-5 flex items-center justify-between border-b border-slate-800 pb-3">
            <span className="text-sm font-semibold text-white">
              {mode === "forgot" ? "Reset Password" : "Enter Reset Code"}
            </span>
            <button
              type="button"
              onClick={() => switchMode("login")}
              className="text-xs font-medium text-teal-400 hover:text-teal-300"
            >
              Back to Sign In
            </button>
          </div>
        )}

        {notice && (
          <div className="mb-4 rounded-lg border border-teal-500/40 bg-teal-500/10 px-3 py-2 text-sm text-teal-300">
            {notice}
          </div>
        )}

        {error && (
          <div className="mb-4 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Full Name</label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="First Last"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-teal-500 focus:outline-none"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Email</label>
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-teal-500 focus:outline-none"
            />
          </div>

          {(mode === "login" || mode === "register") && (
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-medium text-slate-300">Password</label>
                {mode === "login" && (
                  <button
                    type="button"
                    onClick={() => switchMode("forgot")}
                    className="text-xs font-medium text-teal-400 hover:text-teal-300"
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <input
                type="password"
                required
                minLength={6}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-teal-500 focus:outline-none"
              />
            </div>
          )}

          {mode === "reset" && (
            <>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-xs font-medium text-slate-300">6-Digit Code</label>
                  <button
                    type="button"
                    onClick={() => switchMode("forgot")}
                    className="text-xs font-medium text-teal-400 hover:text-teal-300"
                  >
                    Resend code
                  </button>
                </div>
                <input
                  type="text"
                  required
                  minLength={6}
                  maxLength={12}
                  value={resetCode}
                  onChange={(e) => setResetCode(e.target.value)}
                  placeholder="123456"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white tracking-widest focus:border-teal-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">New Password</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Minimum 6 characters"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-teal-500 focus:outline-none"
                />
              </div>
            </>
          )}

          {loading && (
            <div className="rounded-lg border border-teal-500/30 bg-teal-500/10 px-3 py-2 text-xs text-teal-300 flex items-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin shrink-0" />
              <span>
                Please wait, processing... Wishing you good luck on your job search!
              </span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-teal-600 hover:bg-teal-500 disabled:opacity-50 py-2.5 text-sm font-semibold text-white transition inline-flex items-center justify-center gap-2"
          >
            {loading && <Loader2 className="w-4 h-4 animate-spin" />}
            {loading
              ? "Please wait, processing..."
              : mode === "register"
              ? "Create Account"
              : mode === "forgot"
              ? "Send Reset Code"
              : mode === "reset"
              ? "Update Password"
              : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
}
