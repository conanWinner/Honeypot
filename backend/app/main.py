"""Honeypot API. One process: the Giả Nạn victim agent, the library, and the moderation queue."""

import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import Settings, get_settings
from app.database import init_database, make_engine, make_session_factory
from app.llm.base import LLMError
from app.llm.factory import build_provider
from app.services.library import backfill_embeddings, seed

log = logging.getLogger("gianan")


def _warm_llm(provider, background: bool) -> dict:
    """One short router ping so the first real turn does not pay the cold start."""
    report = {"ok": True, "mock": bool(provider.is_mock), "latency_ms": 0, "model": getattr(provider, "model", ""), "error": "", "warming": background}

    def run() -> None:
        started = time.perf_counter()
        try:
            from app.agent.schemas import PersonaOutput

            provider.complete(PersonaOutput, "Trả một JSON ngắn.", "ping", 0, role="persona", max_tokens=16, timeout=8)
            report["ok"] = True
            report["error"] = ""
        except Exception as exc:  # noqa: BLE001
            report["ok"] = False
            report["error"] = str(exc)[:180]
        report["latency_ms"] = int((time.perf_counter() - started) * 1000)
        report["model"] = getattr(provider, "model", "")
        report["warming"] = False

    if not background:
        return report
    threading.Thread(target=run, name="llm-warmup", daemon=True).start()
    return report


def _backfill(factory, provider) -> None:
    if provider.is_mock or getattr(provider, "embeddings_mock", False):
        return

    def run() -> None:
        try:
            with factory() as session:
                count = backfill_embeddings(session, provider)
                session.commit()
            if count:
                log.info("Đã gắn embedding cho %s kịch bản.", count)
        except Exception as exc:
            from app.llm.gemini import note_embed_failure

            note_embed_failure(exc, "Chưa gắn được embedding. Tìm theo từ khóa vẫn chạy.")

    threading.Thread(target=run, name="embed-backfill", daemon=True).start()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO), format="%(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.database_url)
        init_database(engine)
        factory = make_session_factory(engine)
        app.state.engine = engine
        app.state.Session = factory
        app.state.provider = build_provider(settings)
        with factory() as session:
            seed(session)
            from app.agentb.personas import seed_personas

            seed_personas(session)
            from app.agentb.library import fill_new_columns

            fill_new_columns(session)
            from app.services.training import purge_old_sessions

            purge_old_sessions(session)
            session.commit()
        _backfill(factory, app.state.provider)
        app.state.llm_health = _warm_llm(app.state.provider, background=not app.state.provider.is_mock)
        stop_purge = threading.Event()

        def _purge_loop() -> None:
            while not stop_purge.wait(6 * 60 * 60):
                try:
                    with factory() as session:
                        from app.services.training import purge_old_sessions

                        purge_old_sessions(session)
                        session.commit()
                except Exception:
                    log.warning("Không dọn được phiên luyện tập cũ.", exc_info=True)

        threading.Thread(target=_purge_loop, name="training-purge", daemon=True).start()
        from app.agentb.runner import Runner
        from app.api.b_routes import start_background

        app.state.runner = Runner(factory, app.state.provider, settings)
        stop_b = start_background(app)
        yield
        stop_b.set()
        stop_purge.set()
        engine.dispose()

    app = FastAPI(
        title="Honeypot",
        version="1.0.0",
        summary="Honeypot — AI đóng vai nạn nhân, bóc kịch bản lừa đảo. Vai Giả Nạn giữ cuộc thoại.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    origins = [item.strip() for item in settings.cors_origins.split(",") if item.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    if settings.rate_limit_enabled:
        from app.ratelimit import RateLimiter, RateLimitMiddleware

        app.state.rate_limiter = RateLimiter(settings)
        app.add_middleware(RateLimitMiddleware, limiter=app.state.rate_limiter)
    from app.api.training import router as training_router

    app.include_router(router, prefix="/api")
    from app.api.b_routes import router as b_router

    app.include_router(b_router, prefix="/api")

    from pathlib import Path

    from fastapi.responses import FileResponse

    demo_page = Path(__file__).resolve().parent / "static" / "demo.html"

    @app.get("/demo", include_in_schema=False)
    def demo_screen():
        return FileResponse(demo_page, media_type="text/html")
    app.include_router(training_router, prefix="/api")

    @app.exception_handler(LLMError)
    async def llm_error(_request, exc: LLMError):
        from fastapi.responses import JSONResponse

        log.warning("LLM lỗi, không trả nội dung upstream: %s", type(exc).__name__)
        return JSONResponse(status_code=503, content={"detail": "Mô hình đang bận. Thử lại sau."})

    return app


app = create_app()
