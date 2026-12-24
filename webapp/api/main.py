"""HealthAgent FastAPI backend.

Wraps the existing Streamlit/Python logic under `browser-agent-test/` and
exposes a clean REST + SSE surface for the Next.js (port 3000) frontend.

The legacy package is imported as a library via sys.path insertion below —
we do NOT modify anything inside `browser-agent-test/`.

Run:
    pip install -r requirements.txt
    uvicorn main:app --reload --port 8000
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# ── sys.path shim ──────────────────────────────────────────────────────────
# Make `browser-agent-test/` importable as a flat package of modules
# (db, agent_tools, alert_agent, webhook, shift_brief, ...).
# This runs BEFORE any `from services.* import ...` so the service modules
# can `import db`, `import agent_tools`, etc. without issue.
_HERE = Path(__file__).resolve().parent
_LEGACY = (_HERE.parent.parent / "browser-agent-test").resolve()
if str(_LEGACY) not in sys.path:
    sys.path.insert(0, str(_LEGACY))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(_HERE / ".env")
load_dotenv(_LEGACY / ".env", override=False)  # fall back to legacy .env

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from slowapi import _rate_limit_exceeded_handler  # noqa: E402
from slowapi.errors import RateLimitExceeded  # noqa: E402
from slowapi.middleware import SlowAPIMiddleware  # noqa: E402
from dependencies.rate_limit import limiter  # noqa: E402

from routers import (  # noqa: E402
    alerts,
    auth,
    chat,
    diagnoses,
    documents,
    kb,
    patients,
    reminders,
    research,
    risk,
    system,
    users,
    webhook,
)
from services.reminder_scheduler import scheduler_loop  # noqa: E402

log = logging.getLogger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the background reminder scheduler, stop it cleanly on shutdown."""
    stop = asyncio.Event()
    task = asyncio.create_task(scheduler_loop(stop))
    try:
        yield
    finally:
        stop.set()
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass


app = FastAPI(
    title="HealthAgent API",
    description="REST + SSE backend wrapping the legacy browser-agent-test package.",
    version="0.1.0",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# ── CORS: allow the Next.js dev server + any explicit extras from env ─────
_default_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
_extra = [o.strip() for o in os.getenv("CORS_EXTRA_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_default_origins + _extra,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)


# ── routers ────────────────────────────────────────────────────────────────
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(research.router, prefix="/api/research", tags=["research"])
app.include_router(patients.router, prefix="/api/patients", tags=["patients"])
app.include_router(documents.router, prefix="/api/patients", tags=["documents"])
app.include_router(diagnoses.router, prefix="/api/patients", tags=["diagnoses"])
app.include_router(alerts.router, prefix="/api/alerts", tags=["alerts"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(system.router, prefix="/api/system", tags=["system"])
app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(reminders.router, prefix="/api/reminders", tags=["reminders"])
app.include_router(kb.router, prefix="/api/kb", tags=["kb"])
app.include_router(risk.router, prefix="/api/risk", tags=["risk"])
app.include_router(risk.patient_risk_router, prefix="/api/patients", tags=["patient-risk"])
app.include_router(webhook.router, prefix="/webhook", tags=["webhook"])


# ── root + health ──────────────────────────────────────────────────────────
@app.get("/")
def root() -> dict:
    return {
        "service": "HealthAgent API",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health")
def health() -> dict:
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("API_PORT", "8000")),
        reload=True,
    )
