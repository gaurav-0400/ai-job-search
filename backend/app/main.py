from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import applications, auth, jobs, profile, settings as llm_settings

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Multi-user AI Job Search & Application Copilot (FastAPI + PostgreSQL + Groq/Any LLM)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(llm_settings.router)
app.include_router(profile.router)
app.include_router(jobs.router)
app.include_router(applications.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME}
