from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import encrypt_secret
from app.models.user import User
from app.routers.auth import serialize_user
from app.schemas.common import LLMSettingsUpdate, LLMTestRequest
from app.services.llm_provider import (
    PROVIDER_DEFAULTS,
    LLMError,
    call_llm,
    fetch_available_models,
    resolve_user_llm_config,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/llm")
def get_llm_settings(current_user: User = Depends(get_current_user)):
    """Return current user's masked LLM configuration and supported provider presets."""
    return {
        "user": serialize_user(current_user),
        "providers": PROVIDER_DEFAULTS,
    }


@router.put("/llm")
def update_llm_settings(
    payload: LLMSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save per-user LLM provider, model, base URL, and optional encrypted API key."""
    current_user.llm_provider = payload.llm_provider.lower().strip()
    current_user.llm_model = payload.llm_model.strip()
    current_user.llm_base_url = payload.llm_base_url.strip()

    if payload.llm_api_key is not None:
        trimmed = payload.llm_api_key.strip()
        current_user.llm_api_key_encrypted = encrypt_secret(trimmed) if trimmed else ""

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return {"user": serialize_user(current_user), "providers": PROVIDER_DEFAULTS}


@router.post("/llm/test")
async def test_llm_connection(
    payload: LLMTestRequest,
    current_user: User = Depends(get_current_user),
):
    """Test connectivity with Groq, OpenAI, Gemini, OpenRouter, or a custom endpoint."""
    override = {
        k: v
        for k, v in {
            "llm_provider": payload.llm_provider,
            "llm_model": payload.llm_model,
            "llm_base_url": payload.llm_base_url,
            "llm_api_key": payload.llm_api_key,
        }.items()
        if v is not None and v != ""
    }
    cfg = resolve_user_llm_config(current_user, override)
    try:
        reply = await call_llm(
            "You are a health check responder. Reply briefly.",
            "Reply with OK",
            cfg,
            temperature=0.0,
            max_tokens=128,
        )
        return {"ok": True, "provider": cfg.provider, "model": cfg.model, "reply": reply.strip()}
    except LLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/llm/models")
async def list_llm_models(
    payload: LLMTestRequest,
    current_user: User = Depends(get_current_user),
):
    """Fetch live available chat models for the active or provided API key."""
    override = {
        k: v
        for k, v in {
            "llm_provider": payload.llm_provider,
            "llm_model": payload.llm_model,
            "llm_base_url": payload.llm_base_url,
            "llm_api_key": payload.llm_api_key,
        }.items()
        if v is not None and v != ""
    }
    cfg = resolve_user_llm_config(current_user, override)
    try:
        models = await fetch_available_models(cfg)
        return {"provider": cfg.provider, "models": models}
    except LLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
