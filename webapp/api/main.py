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

import os
import sys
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

from routers import alerts, auth, chat, patients, research, system, webhook  # noqa: E402

app = FastAPI(
    title="HealthAgent API",
    description="REST + SSE backend wrapping the legacy browser-agent-test package.",
    version="0.1.0",
)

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
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── routers ────────────────────────────────────────────────────────────────
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(research.router, prefix="/api/research", tags=["research"])
app.include_router(patients.router, prefix="/api/patients", tags=["patients"])
app.include_router(alerts.router, prefix="/api/alerts", tags=["alerts"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(system.router, prefix="/api/system", tags=["system"])
app.include_router(webhook.router, prefix="/webhook", tags=["webhook"])


# ── root + health ──────────────────────────────────────────────────────────
@app.get("/")
def root() -> dict:
    return {
        "service": "HealthAgent API",
        "status": "running",
        "docs": "/docs",
        "legacy_path": str(_LEGACY),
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
