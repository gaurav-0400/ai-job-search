import { useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, ChevronDown, ChevronUp, KeyRound, Plus, Save, Trash2, Upload, X } from "lucide-react";
import api from "../api/client";

const INDIA_MID_LEVEL_PRESETS = [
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
const INDIA_PRESET_KEYS = new Set(
  INDIA_MID_LEVEL_PRESETS.map((p) => `${p.provider}:${p.slug.toLowerCase()}`)
);

const PRESET_LANGUAGES = ["English", "Hindi", "Punjabi"];
const INDIA_IT_LOCATIONS = [
  "Ahmedabad",
  "Bengaluru",
  "Bhubaneswar",
  "Chandigarh",
  "Chennai",
  "Coimbatore",
  "Delhi",
  "Delhi NCR",
  "Gandhinagar (GIFT City)",
  "Greater Noida",
  "Gurugram",
  "Hyderabad",
  "India",
  "Indore",
  "Jaipur",
  "Kochi",
  "Kolkata",
  "Lucknow",
  "Mohali",
  "Mumbai",
  "Nagpur",
  "Navi Mumbai",
  "Noida",
  "Panchkula",
  "Pune",
  "Remote",
  "Remote (India)",
  "Surat",
  "Thiruvananthapuram",
  "Vadodara",
  "Visakhapatnam",
];
const TOP_IT_HUBS_AND_REMOTE = [
  "Ahmedabad",
  "Bengaluru",
  "Chandigarh",
  "Gurugram",
  "Hyderabad",
  "Mohali",
  "Mumbai",
  "Noida",
  "Pune",
  "Remote",
];
const CEFR_LEVEL_OPTIONS = [
  { value: "A1", label: "A1 (Beginner - Basic words & phrases)" },
  { value: "A2", label: "A2 (Elementary - Simple daily conversations)" },
  { value: "B1", label: "B1 (Intermediate - Comfortable at work)" },
  { value: "B2", label: "B2 (Upper-Intermediate - Fluent professional)" },
  { value: "C1", label: "C1 (Advanced - Complex technical & leadership)" },
  { value: "C2", label: "C2 (Proficient / Native - Full mastery)" },
];

function normalizeLanguageLevel(level) {
  const raw = (level || "").trim();
  const low = raw.toLowerCase();
  if (["a1", "a2", "b1", "b2", "c1", "c2"].includes(low)) return low.toUpperCase();
  if (low.includes("native")) return "C2";
  if (low.includes("fluent") || low.includes("advanced")) return "C1";
  if (low.includes("upper")) return "B2";
  if (low.includes("intermediate") || low.includes("conversational")) return "B1";
  if (low.includes("elementary")) return "A2";
  if (low.includes("beginner") || low.includes("basic")) return "A1";
  return raw;
}

function normalizeSpokenLanguages(items) {
  if (!Array.isArray(items) || items.length === 0) {
    return [{ language: "English", level: "B1", notes: "" }];
  }
  return items.map((item) => ({
    ...item,
    language: (item.language || "").trim(),
    level: normalizeLanguageLevel(item.level),
    notes: item.notes || "",
  }));
}

export default function SetupView({ user, onUserUpdated }) {
  const [profile, setProfile] = useState(null);
  const firstBoardSlugRef = useRef(null);
  const locationMenuRef = useRef(null);
  const [showAtsBoards, setShowAtsBoards] = useState(true);
  const [locationMenuOpen, setLocationMenuOpen] = useState(false);
  const [locationSearch, setLocationSearch] = useState("");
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
  const [toast, setToast] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4500);
    return () => clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    if (!locationMenuOpen) return;
    function handleOutsideClick(event) {
      if (locationMenuRef.current && !locationMenuRef.current.contains(event.target)) {
        setLocationMenuOpen(false);
        setLocationSearch("");
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [locationMenuOpen]);

  function showPopup(type, text) {
    setToast({ type, text });
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function loadAll() {
    try {
      const [pRes, sRes] = await Promise.all([api.get("/profile"), api.get("/settings/llm")]);
      setProfile({
        ...pRes.data,
        work_authorization: (pRes.data.work_authorization || "").trim() ? pRes.data.work_authorization : "India",
        spoken_languages: normalizeSpokenLanguages(pRes.data.spoken_languages),
      });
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
      setProfile({
        ...data.profile,
        work_authorization: (data.profile.work_authorization || "").trim() ? data.profile.work_authorization : "India",
        spoken_languages: normalizeSpokenLanguages(data.profile.spoken_languages),
      });
      setTargetRolesText((data.profile.target_roles || []).join(", "));
      setPreferredLocationsText((data.profile.preferred_locations || []).join(", "));
      const uploadMessage = data.parsed_with_llm
        ? "CV PDF parsed and target roles updated into your profile!"
        : data.warning || "CV text extracted.";
      setStatusMsg(uploadMessage);
      showPopup("success", uploadMessage);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "CV upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveProfile(e) {
    e.preventDefault();
    setErrorMsg("");
    setStatusMsg("");

    const parsedRoles = targetRolesText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const parsedLocations = preferredLocationsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const cleanedLanguages = (profile.spoken_languages || [])
      .map((l) => ({
        language: l.language === "__other__" ? "" : (l.language || "").trim(),
        level: (l.level || "").trim(),
        notes: l.notes || "",
      }))
      .filter((l) => l.language && l.level);

    if (parsedRoles.length === 0) {
      const msg = "Target Roles is required. Add at least one job role (or upload your CV PDF).";
      setErrorMsg(msg);
      showPopup("error", msg);
      return;
    }
    if (parsedLocations.length === 0) {
      const msg = "Preferred Locations is required. Enter at least one city or Remote.";
      setErrorMsg(msg);
      showPopup("error", msg);
      return;
    }
    if (cleanedLanguages.length === 0) {
      const msg = "Spoken Working Languages is required. Select at least one language and CEFR level.";
      setErrorMsg(msg);
      showPopup("error", msg);
      return;
    }

    setBusy(true);
    try {
      const cleanedSources = (profile.ats_sources || []).filter(
        (s) => (s.slug || "").trim() || (s.company_name || "").trim()
      );
      const payload = {
        ...profile,
        target_roles: parsedRoles,
        preferred_locations: parsedLocations,
        spoken_languages: cleanedLanguages,
        ats_sources: cleanedSources,
      };
      const { data } = await api.put("/profile", payload);
      setProfile({
        ...data,
        spoken_languages: normalizeSpokenLanguages(data.spoken_languages),
      });
      setTargetRolesText((data.target_roles || []).join(", "));
      setPreferredLocationsText((data.preferred_locations || []).join(", "));
      setStatusMsg("Candidate profile saved to Database.");
      showPopup("success", "Candidate profile saved to Database.");
    } catch (err) {
      const msg = err.response?.data?.detail || "Failed to save profile";
      setErrorMsg(msg);
      showPopup("error", msg);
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
              value={profile.work_authorization ?? ""}
              onChange={(e) => setProfile({ ...profile, work_authorization: e.target.value })}
              placeholder="India (or India: authorized to work in India)"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Current Employment Status</label>
            <input
              type="text"
              value={profile.employment_status ?? ""}
              onChange={(e) => setProfile({ ...profile, employment_status: e.target.value })}
              placeholder="Working as your role (e.g. Working as Python Developer)"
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
            <label className="block text-xs text-slate-400 mb-1">
              Target Roles (comma-separated, auto-extracted from CV + editable) <span className="text-rose-400">*</span>
            </label>
            <input
              type="text"
              required
              value={targetRolesText}
              onChange={(e) => setTargetRolesText(e.target.value)}
              placeholder="Python Developer, FastAPI Developer, AI Engineer"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
              <label className="block text-xs text-slate-400">
                Preferred Locations (IT Hubs &amp; Remote) <span className="text-rose-400">*</span>
              </label>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const current = preferredLocationsText
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean);
                    const seen = new Set(current.map((c) => c.toLowerCase()));
                    const merged = [...current];
                    for (const city of TOP_IT_HUBS_AND_REMOTE) {
                      if (!seen.has(city.toLowerCase())) {
                        merged.push(city);
                        seen.add(city.toLowerCase());
                      }
                    }
                    setPreferredLocationsText(merged.join(", "));
                  }}
                  className="text-[11px] font-medium text-teal-400 hover:text-teal-300"
                >
                  + Top IT Hubs &amp; Remote
                </button>
                {preferredLocationsText.trim() && (
                  <button
                    type="button"
                    onClick={() => setPreferredLocationsText("")}
                    className="text-[11px] text-slate-400 hover:text-rose-400"
                  >
                    Clear
                  </button>
                )}
              </div>
            </div>
            {(() => {
              const selectedLocs = preferredLocationsText
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean);
              const selectedLower = new Set(selectedLocs.map((c) => c.toLowerCase()));
              const filteredCities = INDIA_IT_LOCATIONS.filter((loc) =>
                loc.toLowerCase().includes(locationSearch.trim().toLowerCase())
              );

              function toggleCity(city) {
                if (selectedLower.has(city.toLowerCase())) {
                  setPreferredLocationsText(
                    selectedLocs.filter((c) => c.toLowerCase() !== city.toLowerCase()).join(", ")
                  );
                } else {
                  setPreferredLocationsText([...selectedLocs, city].join(", "));
                }
              }

              function closeLocationMenu() {
                setLocationMenuOpen(false);
                setLocationSearch("");
              }

              return (
                <div className="space-y-2" ref={locationMenuRef}>
                  <div className="relative">
                    <button
                      type="button"
                      onClick={() => (locationMenuOpen ? closeLocationMenu() : setLocationMenuOpen(true))}
                      className="w-full flex items-center justify-between rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white hover:border-teal-500 transition"
                    >
                      <span className="truncate">
                        {selectedLocs.length > 0
                          ? `${selectedLocs.length} location(s) selected — click to pick more (A–Z)`
                          : "Select multiple Indian IT Hubs & Remote (A–Z)..."}
                      </span>
                      {locationMenuOpen ? (
                        <ChevronUp className="w-4 h-4 shrink-0 text-teal-400" />
                      ) : (
                        <ChevronDown className="w-4 h-4 shrink-0 text-teal-400" />
                      )}
                    </button>

                    {locationMenuOpen && (
                      <div className="fixed top-4 left-1/2 -translate-x-1/2 z-50 w-[min(94vw,820px)] rounded-2xl border border-slate-700 bg-slate-900/90 shadow-2xl p-4 space-y-3">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-white">
                            Select Preferred Locations — Indian IT Hubs &amp; Remote (A–Z)
                          </span>
                          <button
                            type="button"
                            onClick={closeLocationMenu}
                            className="rounded-lg p-1 text-slate-400 hover:text-white"
                            aria-label="Close location picker"
                          >
                            <X className="w-4 h-4" />
                          </button>
                        </div>

                        <div className="relative">
                          <input
                            type="text"
                            value={locationSearch}
                            onChange={(e) => setLocationSearch(e.target.value)}
                            placeholder="Search city (e.g. Del -> pick Delhi & Delhi NCR)..."
                            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 pr-16 text-xs text-white"
                          />
                          {locationSearch && (
                            <button
                              type="button"
                              onClick={() => setLocationSearch("")}
                              className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-2 py-0.5 text-[11px] font-medium text-teal-400 hover:text-teal-300"
                            >
                              Clear
                            </button>
                          )}
                        </div>

                        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-1.5">
                          {filteredCities.length === 0 ? (
                            <div className="col-span-full px-2 py-2 text-xs text-slate-400">
                              No matching preset city. You can type it in the box below.
                            </div>
                          ) : (
                            filteredCities.map((loc) => {
                              const checked = selectedLower.has(loc.toLowerCase());
                              return (
                                <label
                                  key={loc}
                                  className={`flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs cursor-pointer transition border ${
                                    checked
                                      ? "border-teal-500/40 bg-teal-500/15 text-teal-300 font-semibold"
                                      : "border-transparent text-slate-200 hover:bg-slate-800/70"
                                  }`}
                                >
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={() => toggleCity(loc)}
                                    className="h-3.5 w-3.5 shrink-0 accent-teal-500"
                                  />
                                  <span className="truncate">{loc}</span>
                                </label>
                              );
                            })
                          )}
                        </div>

                        <div className="flex items-center justify-between pt-2 border-t border-slate-800 text-xs">
                          <span className="text-slate-400">{selectedLocs.length} location(s) selected</span>
                          <div className="flex items-center gap-2">
                            {selectedLocs.length > 0 && (
                              <button
                                type="button"
                                onClick={() => setPreferredLocationsText("")}
                                className="rounded-lg border border-slate-700 hover:border-rose-500 px-3 py-1.5 text-xs text-slate-300 hover:text-rose-400"
                              >
                                Clear All
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={closeLocationMenu}
                              className="rounded-lg bg-teal-600 hover:bg-teal-500 px-4 py-1.5 text-xs font-semibold text-white"
                            >
                              Done
                            </button>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  {selectedLocs.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {selectedLocs.map((loc) => (
                        <span
                          key={loc}
                          className="inline-flex items-center gap-1 rounded-full border border-teal-500/30 bg-teal-500/10 px-2.5 py-0.5 text-xs font-medium text-teal-300"
                        >
                          {loc}
                          <button
                            type="button"
                            onClick={() => toggleCity(loc)}
                            className="hover:text-rose-400"
                            aria-label={`Remove ${loc}`}
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </span>
                      ))}
                    </div>
                  )}

                  <input
                    type="text"
                    required
                    value={preferredLocationsText}
                    onChange={(e) => setPreferredLocationsText(e.target.value)}
                    placeholder="Selected cities appear above (or type custom location, comma-separated)"
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-300"
                  />
                </div>
              );
            })()}
          </div>
        </div>

        {/* Spoken Languages (Language Gate) */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <label className="text-xs font-medium text-slate-300">
              Spoken Working Languages (feeds Language Gate) <span className="text-rose-400">*</span>
            </label>
            <button
              type="button"
              onClick={() =>
                setProfile({
                  ...profile,
                  spoken_languages: [
                    ...(profile.spoken_languages || []),
                    { language: "English", level: "B1", notes: "" },
                  ],
                })
              }
              className="inline-flex items-center gap-1 text-xs text-teal-400 hover:text-teal-300"
            >
              <Plus className="w-3.5 h-3.5" /> Add Language
            </button>
          </div>
          <div className="space-y-2">
            {(profile.spoken_languages || []).map((lang, idx) => {
              const isPresetLang = PRESET_LANGUAGES.includes(lang.language);
              const isOtherMode = lang.language === "__other__" || (!isPresetLang && lang.language !== "");
              const selectLangValue = isPresetLang ? lang.language : isOtherMode ? "__other__" : "";
              const isKnownCefr = CEFR_LEVEL_OPTIONS.some((opt) => opt.value === lang.level);

              return (
                <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                  <div className="col-span-5">
                    {!isOtherMode ? (
                      <select
                        required
                        value={selectLangValue}
                        onChange={(e) => {
                          const val = e.target.value;
                          const next = [...profile.spoken_languages];
                          next[idx] = { ...next[idx], language: val };
                          setProfile({ ...profile, spoken_languages: next });
                        }}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                      >
                        <option value="">Select Language...</option>
                        {PRESET_LANGUAGES.map((l) => (
                          <option key={l} value={l}>
                            {l}
                          </option>
                        ))}
                        <option value="__other__">Other...</option>
                      </select>
                    ) : (
                      <div className="relative">
                        <input
                          type="text"
                          required
                          autoFocus={lang.language === "__other__"}
                          placeholder="Type language (e.g. Urdu)"
                          value={lang.language === "__other__" ? "" : lang.language}
                          onChange={(e) => {
                            const next = [...profile.spoken_languages];
                            next[idx] = {
                              ...next[idx],
                              language: e.target.value || "__other__",
                            };
                            setProfile({ ...profile, spoken_languages: next });
                          }}
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 pr-8 text-sm text-white"
                        />
                        <button
                          type="button"
                          title="Back to language dropdown"
                          onClick={() => {
                            const next = [...profile.spoken_languages];
                            next[idx] = { ...next[idx], language: "" };
                            setProfile({ ...profile, spoken_languages: next });
                          }}
                          className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                  <select
                    required
                    value={lang.level}
                    onChange={(e) => {
                      const next = [...profile.spoken_languages];
                      next[idx] = { ...next[idx], level: e.target.value };
                      setProfile({ ...profile, spoken_languages: next });
                    }}
                    className="col-span-6 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                  >
                    <option value="">Select CEFR Proficiency Level...</option>
                    {CEFR_LEVEL_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                    {lang.level && !isKnownCefr && (
                      <option value={lang.level}>{lang.level} (Current)</option>
                    )}
                  </select>
                  <button
                    type="button"
                    disabled={(profile.spoken_languages || []).length <= 1}
                    onClick={() => {
                      const next = profile.spoken_languages.filter((_, i) => i !== idx);
                      setProfile({ ...profile, spoken_languages: next });
                    }}
                    title="Remove language"
                    className="col-span-1 flex items-center justify-center rounded-lg border border-slate-800 py-1.5 text-slate-400 hover:text-rose-400 disabled:opacity-40"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              );
            })}
          </div>
        </div>

        {/* ATS Sources to Monitor */}
        {(() => {
          const currentSources = profile.ats_sources || [];
          const presetRows = currentSources.filter((s) =>
            INDIA_PRESET_KEYS.has(`${s.provider}:${(s.slug || "").trim().toLowerCase()}`)
          );
          const loadedPresetCount = presetRows.length;
          const enabledPresetCount = presetRows.filter((s) => s.enabled !== false).length;
          const presetsChecked = loadedPresetCount > 0 && enabledPresetCount > 0;
          const enabledTotalCount = currentSources.filter((s) => s.enabled !== false).length;

          return (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="text-xs font-medium text-slate-300">
                  Free Public ATS Company Boards to Scrape ({enabledTotalCount}/{currentSources.length} active)
                </label>
                <div className="flex flex-wrap items-center gap-2.5">
                  <label className="inline-flex items-center gap-2 cursor-pointer rounded-lg border border-indigo-500/40 bg-indigo-500/10 hover:bg-indigo-500/20 px-3.5 py-2 text-sm font-semibold text-indigo-300 transition">
                    <input
                      type="checkbox"
                      checked={presetsChecked}
                      onChange={(e) => {
                        const checked = e.target.checked;
                        if (loadedPresetCount === 0 && checked) {
                          const toAdd = INDIA_MID_LEVEL_PRESETS.map((p) => ({ ...p, enabled: true }));
                          setProfile((prev) => ({
                            ...prev,
                            ats_sources: [...(prev.ats_sources || []), ...toAdd],
                          }));
                          const msg = `Loaded & enabled ${toAdd.length} India Mid-Level preset boards. Click Save Candidate Profile.`;
                          setStatusMsg(msg);
                          showPopup("success", msg);
                          return;
                        }
                        setProfile((prev) => ({
                          ...prev,
                          ats_sources: (prev.ats_sources || []).map((s) =>
                            INDIA_PRESET_KEYS.has(`${s.provider}:${(s.slug || "").trim().toLowerCase()}`)
                              ? { ...s, enabled: checked }
                              : s
                          ),
                        }));
                        const msg = checked
                          ? `Enabled ${loadedPresetCount} India Mid-Level preset board(s) for scraping. Click Save Candidate Profile.`
                          : `Paused ${loadedPresetCount} India Mid-Level preset board(s) (will not scrape). Click Save Candidate Profile.`;
                        setStatusMsg(msg);
                        showPopup("success", msg);
                      }}
                      className="h-4 w-4 accent-teal-500"
                    />
                    <span>
                      Scrape India Mid-Level Presets ({loadedPresetCount > 0 ? `${enabledPresetCount}/${loadedPresetCount}` : INDIA_MID_LEVEL_PRESETS.length})
                    </span>
                  </label>

                  <button
                    type="button"
                    onClick={() => setShowAtsBoards((v) => !v)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 hover:border-teal-500 bg-slate-950 px-3 py-2 text-xs font-medium text-slate-300"
                  >
                    {showAtsBoards ? (
                      <>
                        <ChevronUp className="w-4 h-4 text-teal-400" /> Hide List ({currentSources.length})
                      </>
                    ) : (
                      <>
                        <ChevronDown className="w-4 h-4 text-teal-400" /> Show List ({currentSources.length})
                      </>
                    )}
                  </button>

                  {loadedPresetCount > 0 && (
                    <button
                      type="button"
                      onClick={() => {
                        setProfile((prev) => ({
                          ...prev,
                          ats_sources: (prev.ats_sources || []).filter(
                            (s) => !INDIA_PRESET_KEYS.has(`${s.provider}:${(s.slug || "").trim().toLowerCase()}`)
                          ),
                        }));
                        const msg = `Removed ${loadedPresetCount} India Mid-Level preset board(s) from list.`;
                        setStatusMsg(msg);
                        showPopup("success", msg);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 hover:bg-rose-500/20 px-2.5 py-2 text-xs font-medium text-rose-300"
                      title="Remove all preset rows from the list"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Remove Presets
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => {
                      setShowAtsBoards(true);
                      setProfile((prev) => ({
                        ...prev,
                        ats_sources: [
                          { provider: "zohorecruit", slug: "", company_name: "", enabled: true },
                          ...(prev.ats_sources || []),
                        ],
                      }));
                      showPopup("success", "Added new Company Board row at the top. Enter slug & company name.");
                      setTimeout(() => firstBoardSlugRef.current?.focus(), 0);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-teal-500/40 bg-teal-500/10 hover:bg-teal-500/20 px-3 py-2 text-xs font-medium text-teal-300"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Company Board
                  </button>
                </div>
              </div>

              {showAtsBoards && (
                <div className="space-y-2">
                  {currentSources.map((src, idx) => (
                    <div
                      key={idx}
                      className={`grid grid-cols-12 gap-2 items-center ${
                        src.enabled === false ? "opacity-55" : ""
                      }`}
                    >
                      <div className="col-span-1 flex items-center justify-center">
                        <input
                          type="checkbox"
                          checked={src.enabled !== false}
                          title={src.enabled === false ? "Unchecked: will not scrape" : "Checked: will scrape"}
                          onChange={(e) => {
                            const next = [...profile.ats_sources];
                            next[idx] = { ...next[idx], enabled: e.target.checked };
                            setProfile({ ...profile, ats_sources: next });
                          }}
                          className="h-4 w-4 accent-teal-500 cursor-pointer"
                        />
                      </div>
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
                        ref={idx === 0 ? firstBoardSlugRef : undefined}
                        type="text"
                        placeholder="Board slug (e.g. plane)"
                        value={src.slug}
                        onChange={(e) => {
                          const next = [...profile.ats_sources];
                          next[idx] = { ...next[idx], slug: e.target.value };
                          setProfile({ ...profile, ats_sources: next });
                        }}
                        className="col-span-3 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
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
                        title="Delete board"
                        className="col-span-1 flex items-center justify-center rounded-lg border border-slate-800 py-1.5 text-slate-400 hover:text-rose-400"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })()}

        <button
          type="submit"
          disabled={busy}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-500 px-5 py-2.5 text-sm font-semibold text-white"
        >
          <Save className="w-4 h-4" /> Save Candidate Profile
        </button>
      </form>

      {toast && (
        <div
          role="status"
          className={`fixed bottom-6 right-6 z-50 flex items-center gap-3 rounded-xl border px-5 py-3.5 shadow-2xl text-sm font-semibold transition-all ${
            toast.type === "error"
              ? "border-rose-500 bg-rose-600 text-white"
              : "border-teal-500 bg-teal-600 text-white"
          }`}
        >
          {toast.type === "error" ? (
            <AlertCircle className="w-5 h-5 shrink-0" />
          ) : (
            <CheckCircle2 className="w-5 h-5 shrink-0" />
          )}
          <span>{toast.text}</span>
          <button
            type="button"
            onClick={() => setToast(null)}
            className="ml-2 rounded p-0.5 hover:bg-black/15"
            aria-label="Close notification"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}
    </div>
  );
}
