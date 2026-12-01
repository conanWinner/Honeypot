"""Shared API pieces: database session, operator check, health."""

import hmac
import logging
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import func, select

from app.models import Script

router = APIRouter()
log = logging.getLogger("gianan.api")


def get_db(request: Request):
    session = request.app.state.Session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def require_admin(request: Request, x_admin_token: str = Header(default="")):
    expected = request.app.state.settings.admin_token
    if not expected:
        return
    if not hmac.compare_digest(x_admin_token.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai mã quản trị.")


@router.get("/health")
def health(request: Request, session=Depends(get_db)):
    from app.agentb.library import embedded_count

    provider = request.app.state.provider
    approved = session.scalar(select(func.count()).select_from(Script).where(Script.approved == 1)) or 0
    return {
        "ok": True,
        "service": "Honeypot",
        "llm": {"provider": provider.name, "model": provider.model, "mock": provider.is_mock},
        "embeddings": {
            "model": provider.embed_model,
            "mock": getattr(provider, "embeddings_mock", provider.is_mock),
            "ready": embedded_count(session),
            "published": approved,
        },
        "database": request.app.state.engine.dialect.name,
        "admin_open": not bool(request.app.state.settings.admin_token),
    }


@router.get("/health/llm")
def health_llm(request: Request):
    from app.llm.openai_provider import failover_counts

    report = dict(
        getattr(request.app.state, "llm_health", None)
        or {"ok": False, "mock": True, "latency_ms": None, "model": "", "error": "Chưa có ping.", "warming": False}
    )
    report["failovers"] = failover_counts()
    paused_until = float(getattr(request.app.state.provider, "embed_paused_until", 0) or 0)
    embedder = getattr(request.app.state.provider, "_embedder", None)
    if embedder is not None:
        paused_until = max(paused_until, float(getattr(embedder, "embed_paused_until", 0) or 0))
    report["semantic_search"] = "paused" if time.monotonic() < paused_until else "ok"
    return report
