from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from .api.errors import install_error_handlers
from .api.v1.router import api_router
from .config import get_settings
from .database.session import init_db
from .orchestration.graph import run_manager
from .services.sandbox import DockerSandbox

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    (s.storage_dir / "runs").mkdir(parents=True, exist_ok=True)
    (s.storage_dir / "projects").mkdir(parents=True, exist_ok=True)
    init_db()
    n = run_manager.recover_orphans()
    if n:
        logging.getLogger(__name__).warning("marked %d interrupted run(s) as failed/resumable", n)
    reaped = DockerSandbox(s).reap_orphans()
    if reaped.get("containers") or reaped.get("volumes"):
        logging.getLogger(__name__).warning("removed sandbox leftovers from a previous crash: %s", reaped)
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="ReproForge AI backend", version="0.1.0", lifespan=lifespan,
                  description="Autonomous research-paper-to-code reproducibility engine (PS15). "
                              "Component-level reproduction of CPU-friendly algorithms.")
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()],
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition"])
    install_error_handlers(app)
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/", include_in_schema=False)
    @app.get("/api/v1", include_in_schema=False)
    async def open_docs():
        return RedirectResponse("/docs")

    @app.get("/api/v1/health", tags=["system"])
    def health():
        sb = DockerSandbox(s).check()
        return {"status": "ok", "llm_provider": s.resolved_provider, "sandbox": sb,
                "orchestration_available": run_manager.available(),
                "gemini_configured": bool(s.gemini_api_key)}  # never returns the key

    return app


app = create_app()
