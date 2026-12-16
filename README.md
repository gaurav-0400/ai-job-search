# Ai-Job_Search

Multi-user AI Job Search & Application Copilot built with **FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL + JWT + pypdf + LaTeX** and **React + Vite + Tailwind CSS + Axios**.

## Architecture

```text
Ai-Job_Search/
├── backend/          # FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL + JWT + pypdf + LaTeX
├── frontend/         # React + Vite + Tailwind CSS + Axios
└── README.md
```

### Core Workflow (Multi-User Web App)
1. **Auth & Setup (`/setup`):** Register/Login with JWT. Upload CV PDF (`pypdf`) and configure **any LLM provider key** (Groq free tier default, OpenAI, Google Gemini, OpenRouter, or custom OpenAI-compatible URL).
2. **Free Job Discovery & Safe Import (`/scrape`):** Pull live roles from public ATS boards (**Greenhouse, Lever, Ashby**) and free JSON feeds (**RemoteOK, Arbeitnow**), or import any URL/JD text through `robots.txt` + prompt-injection `posting_guard`.
3. **Gates & Triage Ranker (`/rank`):** Runs Eligibility Gate, Language Gate, Location Filter, and weighted dimension scoring (`Technical 30%`, `Experience 25%`, `Behavioral 15%`, `Career 30%`).
4. **Apply Studio (`/apply`):** Two-pass **Drafter + Reviewer** pipeline with Factual Grounding Audit, Echo-Trap checker, LaTeX PDF compilation (`lualatex` CV + `xelatex` Cover Letter), `pypdf` ATS text-layer verification, and grounded portal form answers.
5. **Outcome Tracker & Interview Prep (`/outcome`, `/interview`):** Funnel analytics, status tracking, and STAR-grounded interview prep packs.

---

## Quick Start (Windows PowerShell)

### 1. Database (PostgreSQL)
Create a database named `ai_job_search` in PostgreSQL, then configure `backend/.env` (copy from `backend/.env.example`):

```powershell
cd backend
Copy-Item .env.example .env
# Edit .env with your PostgreSQL password & SECRET_KEY
.\venv\Scripts\alembic.exe upgrade head
```

### 2. Run Backend
```powershell
cd backend
activate venv
.\venv\Scripts\activate
# .\venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

### 3. Run Frontend
```powershell
cd frontend
npm run dev
```
App URL: http://localhost:5173

### 4. Run Tests
```powershell
cd backend
.\venv\Scripts\python.exe -m pytest -v
```
