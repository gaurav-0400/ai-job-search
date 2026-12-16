import { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Plus, Save, Trash2, Upload } from "lucide-react";
import api from "../api/client";

export default function SetupView({ user, onUserUpdated }) {
  const [profile, setProfile] = useState(null);
  const [targetRolesText, setTargetRolesText] = useState("");
  const [preferredLocationsText, setPreferredLocationsText] = useState("");
  const [providers, setProviders] = useState({});
  const [availableModels, setAvailableModels] = useState([]);
  const [llmForm, setLlmForm] = useState({
    llm_provider: user.llm_provider || "groq",
    llm_model: user.llm_model || "openai/gpt-oss-120b",
    llm_base_url: user.llm_base_url || "",
    llm_api_key: "",
  });
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    loadAll();
  }, []);

  async function loadAll() {
    try {
      const [pRes, sRes] = await Promise.all([api.get("/profile"), api.get("/settings/llm")]);
      setProfile(pRes.data);
      setTargetRolesText((pRes.data.target_roles || []).join(", "));
      setPreferredLocationsText((pRes.data.preferred_locations || []).join(", "));
      setProviders(sRes.data.providers || {});
      const u = sRes.data.user;
      setLlmForm({
        llm_provider: u.llm_provider,
        llm_model: u.llm_model,
        llm_base_url: u.llm_base_url,
        llm_api_key: "",
      });
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Failed to load profile");
    }
  }

  function handleProviderChange(prov) {
    const preset = providers[prov] || {};
    setLlmForm((prev) => ({
      ...prev,
      llm_provider: prov,
      llm_model: preset.model || prev.llm_model,
      llm_base_url: prov === "custom" ? prev.llm_base_url : "",
    }));
  }

  async function saveLlmSettings(e) {
    e.preventDefault();
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const payload = {
        llm_provider: llmForm.llm_provider,
        llm_model: llmForm.llm_model,
        llm_base_url: llmForm.llm_base_url,
      };
      if (llmForm.llm_api_key.trim()) {
        payload.llm_api_key = llmForm.llm_api_key.trim();
      }
      const { data } = await api.put("/settings/llm", payload);
      onUserUpdated(data.user);
      setLlmForm((prev) => ({ ...prev, llm_api_key: "" }));
      setStatusMsg(`Saved LLM settings (${data.user.llm_provider} / ${data.user.llm_model}).`);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Failed to save LLM settings");
    } finally {
      setBusy(false);
    }
  }

  async function testLlm() {
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const { data } = await api.post("/settings/llm/test", {
        llm_provider: llmForm.llm_provider,
        llm_model: llmForm.llm_model,
        llm_base_url: llmForm.llm_base_url,
        llm_api_key: llmForm.llm_api_key || undefined,
      });
      setStatusMsg(`LLM connection OK (${data.provider} / ${data.model}): "${data.reply}"`);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "LLM test failed");
    } finally {
      setBusy(false);
    }
  }

  async function loadModels() {
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const { data } = await api.post("/settings/llm/models", {
        llm_provider: llmForm.llm_provider,
        llm_model: llmForm.llm_model,
        llm_base_url: llmForm.llm_base_url,
        llm_api_key: llmForm.llm_api_key || undefined,
      });
      setAvailableModels(data.models || []);
      if (data.models?.length && !data.models.includes(llmForm.llm_model)) {
        setLlmForm((prev) => ({ ...prev, llm_model: data.models[0] }));
      }
      setStatusMsg(`Loaded ${data.models?.length || 0} live models for ${data.provider}.`);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Could not fetch live models");
    } finally {
      setBusy(false);
    }
  }

  async function handleCvUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const formData = new FormData();
      formData.append("file", file);
      const { data } = await api.post("/profile/upload-cv", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setProfile(data.profile);
      setTargetRolesText((data.profile.target_roles || []).join(", "));
      setPreferredLocationsText((data.profile.preferred_locations || []).join(", "));
      setStatusMsg(
        data.parsed_with_llm
          ? "CV PDF parsed and structured into your profile!"
          : data.warning || "CV text extracted."
      );
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "CV upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveProfile(e) {
    e.preventDefault();
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const payload = {
        ...profile,
        target_roles: targetRolesText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        preferred_locations: preferredLocationsText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      };
      const { data } = await api.put("/profile", payload);
      setProfile(data);
      setTargetRolesText((data.target_roles || []).join(", "));
      setPreferredLocationsText((data.preferred_locations || []).join(", "));
      setStatusMsg("Candidate profile saved to PostgreSQL.");
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Failed to save profile");
    } finally {
      setBusy(false);
    }
  }

  if (!profile) {
    return <div className="text-slate-400 text-sm">Loading setup...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Setup & Onboarding</h2>
          <p className="text-sm text-slate-400">
            Configure your LLM key (Groq, OpenAI, Gemini, or custom) and build your grounded CV profile.
          </p>
        </div>
        <label className="cursor-pointer inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-500 px-4 py-2 text-sm font-semibold text-white transition">
          <Upload className="w-4 h-4" />
          Upload CV PDF
          <input type="file" accept=".pdf" onChange={handleCvUpload} className="hidden" />
        </label>
      </div>

      {statusMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-teal-500/40 bg-teal-500/10 px-4 py-3 text-sm text-teal-200">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {errorMsg}
        </div>
      )}

      {/* LLM Settings Card */}
      <form
        onSubmit={saveLlmSettings}
        className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-4"
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <KeyRound className="w-5 h-5 text-teal-400" />
            <h3 className="text-lg font-semibold text-white">LLM Provider & API Key</h3>
          </div>
          <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-300">
            {user.has_api_key ? `Key active: ${user.masked_api_key}` : "No key saved yet"}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Provider</label>
            <select
              value={llmForm.llm_provider}
              onChange={(e) => handleProviderChange(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              <option value="groq">Groq (Recommended Free Tier)</option>
              <option value="openai">OpenAI</option>
              <option value="gemini">Google Gemini</option>
              <option value="openrouter">OpenRouter</option>
              <option value="custom">Custom OpenAI-Compatible</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Model</label>
            <input
              type="text"
              list="llm-models-list"
              value={llmForm.llm_model}
              onChange={(e) => setLlmForm({ ...llmForm, llm_model: e.target.value })}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
            <datalist id="llm-models-list">
              {availableModels.map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">API Key (leave blank to keep existing)</label>
            <input
              type="password"
              value={llmForm.llm_api_key}
              onChange={(e) => setLlmForm({ ...llmForm, llm_api_key: e.target.value })}
              placeholder={user.has_api_key ? user.masked_api_key : "gsk_... / sk-... / AIza..."}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Custom Base URL (optional)</label>
            <input
              type="text"
              value={llmForm.llm_base_url}
              onChange={(e) => setLlmForm({ ...llmForm, llm_base_url: e.target.value })}
              placeholder="http://localhost:11434/v1"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-500 px-4 py-2 text-sm font-semibold text-white"
          >
            <Save className="w-4 h-4" /> Save LLM Settings
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={testLlm}
            className="rounded-lg border border-slate-700 hover:border-teal-500 px-4 py-2 text-sm font-medium text-slate-200"
          >
            Test Key Connection
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={loadModels}
            className="rounded-lg border border-slate-700 hover:border-indigo-500 px-4 py-2 text-sm font-medium text-slate-200"
          >
            Fetch Live Models
          </button>
        </div>
      </form>

      {/* Candidate Profile Form */}
      <form
        onSubmit={saveProfile}
        className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-6"
      >
        <h3 className="text-lg font-semibold text-white">Candidate Profile (Source of Truth)</h3>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {[
            ["Full Name", "full_name"],
            ["Location", "location"],
            ["Phone", "phone"],
            ["Email", "email"],
            ["LinkedIn URL", "linkedin_url"],
            ["GitHub URL", "github_url"],
          ].map(([label, key]) => (
            <div key={key}>
              <label className="block text-xs text-slate-400 mb-1">{label}</label>
              <input
                type="text"
                value={profile[key] || ""}
                onChange={(e) => setProfile({ ...profile, [key]: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Work Authorization (feeds Eligibility Gate)</label>
            <input
              type="text"
              value={profile.work_authorization || ""}
              onChange={(e) => setProfile({ ...profile, work_authorization: e.target.value })}
              placeholder="India: authorized to work in India"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Current Employment Status</label>
            <input
              type="text"
              value={profile.employment_status || ""}
              onChange={(e) => setProfile({ ...profile, employment_status: e.target.value })}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs text-slate-400 mb-1">Professional Summary</label>
          <textarea
            rows={3}
            value={profile.summary || ""}
            onChange={(e) => setProfile({ ...profile, summary: e.target.value })}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
        </div>

        {/* Target Roles & Locations */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Target Roles (comma-separated)</label>
            <input
              type="text"
              value={targetRolesText}
              onChange={(e) => setTargetRolesText(e.target.value)}
              placeholder="Python Developer, FastAPI Developer, AI Engineer"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Preferred Locations (comma-separated)</label>
            <input
              type="text"
              value={preferredLocationsText}
              onChange={(e) => setPreferredLocationsText(e.target.value)}
              placeholder="Noida, Gurugram, Bengaluru, Remote"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        {/* Spoken Languages (Language Gate) */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <label className="text-xs font-medium text-slate-300">
              Spoken Working Languages (feeds Language Gate)
            </label>
            <button
              type="button"
              onClick={() =>
                setProfile({
                  ...profile,
                  spoken_languages: [
                    ...(profile.spoken_languages || []),
                    { language: "", level: "", notes: "" },
                  ],
                })
              }
              className="inline-flex items-center gap-1 text-xs text-teal-400 hover:text-teal-300"
            >
              <Plus className="w-3.5 h-3.5" /> Add Language
            </button>
          </div>
          <div className="space-y-2">
            {(profile.spoken_languages || []).map((lang, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2">
                <input
                  type="text"
                  placeholder="Language (e.g. English)"
                  value={lang.language}
                  onChange={(e) => {
                    const next = [...profile.spoken_languages];
                    next[idx] = { ...next[idx], language: e.target.value };
                    setProfile({ ...profile, spoken_languages: next });
                  }}
                  className="col-span-5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
                <input
                  type="text"
                  placeholder="Level (e.g. Intermediate)"
                  value={lang.level}
                  onChange={(e) => {
                    const next = [...profile.spoken_languages];
                    next[idx] = { ...next[idx], level: e.target.value };
                    setProfile({ ...profile, spoken_languages: next });
                  }}
                  className="col-span-6 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
                <button
                  type="button"
                  onClick={() => {
                    const next = profile.spoken_languages.filter((_, i) => i !== idx);
                    setProfile({ ...profile, spoken_languages: next });
                  }}
                  className="col-span-1 flex items-center justify-center rounded-lg border border-slate-800 text-slate-400 hover:text-rose-400"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* ATS Sources to Monitor */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <label className="text-xs font-medium text-slate-300">
              Free Public ATS Company Boards to Scrape (Ashby / Greenhouse / Lever / Zoho Recruit / Keka / Workable / Recruitee / SmartRecruiters)
            </label>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => {
                  const presets = [
                    { provider: "zohorecruit", slug: "algoleap", company_name: "Algoleap (Noida/Mumbai/Pune)" },
                    { provider: "zohorecruit", slug: "prioritycommerce", company_name: "Priority IDC (Chandigarh/Mohali)" },
                    { provider: "zohorecruit", slug: "incubxperts", company_name: "IncubXperts (Pune)" },
                    { provider: "zohorecruit", slug: "koantek", company_name: "Koantek (Mumbai)" },
                    { provider: "zohorecruit", slug: "ncircletech", company_name: "nCircle Tech (Pune/Bengaluru)" },
                    { provider: "keka", slug: "coditude", company_name: "Coditude (Pune)" },
                    { provider: "keka", slug: "flentas", company_name: "Flentas (Pune/Mumbai)" },
                    { provider: "keka", slug: "lendenclub", company_name: "LenDenClub (Mumbai/Hyderabad)" },
                    { provider: "greenhouse", slug: "nksecuritiesresearch", company_name: "NK Securities (Gurugram)" },
                    { provider: "greenhouse", slug: "enterpret", company_name: "Enterpret (Bengaluru)" },
                    { provider: "greenhouse", slug: "nexla", company_name: "Nexla (Bengaluru)" },
                    { provider: "ashby", slug: "atlys", company_name: "Atlys (Delhi NCR)" },
                    { provider: "ashby", slug: "level-ai", company_name: "Level AI (Noida/Bengaluru)" },
                    { provider: "ashby", slug: "aiprise", company_name: "AiPrise (Bengaluru)" },
                    { provider: "ashby", slug: "reacher", company_name: "Reacher (Remote India)" },
                    { provider: "smartrecruiters", slug: "BoschGroup", company_name: "Bosch India (Bengaluru/Pune)" },
                    { provider: "recruitee", slug: "clanx", company_name: "Clanx AI (Bengaluru/Remote India)" },
                    { provider: "recruitee", slug: "aftershoot", company_name: "Aftershoot (Delhi/Remote India)" },
                    { provider: "recruitee", slug: "transperfect", company_name: "TransPerfect (Bengaluru/Chennai)" },
                    { provider: "workable", slug: "jove", company_name: "JoVE (India Remote)" },
                  ];
                  const existing = new Set(
                    (profile.ats_sources || []).map((s) => `${s.provider}:${s.slug.toLowerCase()}`)
                  );
                  const toAdd = presets.filter(
                    (p) => !existing.has(`${p.provider}:${p.slug.toLowerCase()}`)
                  );
                  setProfile({
                    ...profile,
                    ats_sources: [...(profile.ats_sources || []), ...toAdd],
                  });
                  setStatusMsg(`Added ${toAdd.length} verified Indian company board(s). Click Save Candidate Profile.`);
                }}
                className="inline-flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300"
              >
                <Plus className="w-3.5 h-3.5" /> Load India Mid-Level Presets
              </button>
              <button
                type="button"
                onClick={() =>
                  setProfile({
                    ...profile,
                    ats_sources: [
                      ...(profile.ats_sources || []),
                      { provider: "zohorecruit", slug: "", company_name: "" },
                    ],
                  })
                }
                className="inline-flex items-center gap-1 text-xs text-teal-400 hover:text-teal-300"
              >
                <Plus className="w-3.5 h-3.5" /> Add Company Board
              </button>
            </div>
          </div>
          <div className="space-y-2">
            {(profile.ats_sources || []).map((src, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2">
                <select
                  value={src.provider}
                  onChange={(e) => {
                    const next = [...profile.ats_sources];
                    next[idx] = { ...next[idx], provider: e.target.value };
                    setProfile({ ...profile, ats_sources: next });
                  }}
                  className="col-span-3 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                >
                  <option value="ashby">Ashby</option>
                  <option value="greenhouse">Greenhouse</option>
                  <option value="lever">Lever</option>
                  <option value="zohorecruit">Zoho Recruit (India)</option>
                  <option value="keka">Keka Hire (India)</option>
                  <option value="workable">Workable</option>
                  <option value="recruitee">Recruitee</option>
                  <option value="smartrecruiters">SmartRecruiters</option>
                </select>
                <input
                  type="text"
                  placeholder="Board slug (e.g. plane)"
                  value={src.slug}
                  onChange={(e) => {
                    const next = [...profile.ats_sources];
                    next[idx] = { ...next[idx], slug: e.target.value };
                    setProfile({ ...profile, ats_sources: next });
                  }}
                  className="col-span-4 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
                <input
                  type="text"
                  placeholder="Company name"
                  value={src.company_name}
                  onChange={(e) => {
                    const next = [...profile.ats_sources];
                    next[idx] = { ...next[idx], company_name: e.target.value };
                    setProfile({ ...profile, ats_sources: next });
                  }}
                  className="col-span-4 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                />
                <button
                  type="button"
                  onClick={() => {
                    const next = profile.ats_sources.filter((_, i) => i !== idx);
                    setProfile({ ...profile, ats_sources: next });
                  }}
                  className="col-span-1 flex items-center justify-center rounded-lg border border-slate-800 text-slate-400 hover:text-rose-400"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <button
          type="submit"
          disabled={busy}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-500 px-5 py-2.5 text-sm font-semibold text-white"
        >
          <Save className="w-4 h-4" /> Save Candidate Profile
        </button>
      </form>
    </div>
  );
}
