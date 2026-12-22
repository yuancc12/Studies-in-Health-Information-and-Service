"""Research orchestration endpoints — Planner → Browser-use → Analyst.

POST /api/research               → kick off a run, returns {session_id}
GET  /api/research/{sid}/stream  → SSE stream of pipeline events

Auth: any authenticated user.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from dependencies.auth import require_any_authenticated
from services.research_pipeline import get_session, start_research, stream_events

log = logging.getLogger("research_router")
router = APIRouter()


class ResearchRequest(BaseModel):
    task: str = Field(..., description="Health-manager's query / research goal")
    model: str | None = None
    max_steps: int | None = None


class ResearchStartResponse(BaseModel):
    session_id: str
    task: str
    model: str
    max_steps: int


@router.post("", response_model=ResearchStartResponse)
async def start(
    req: ResearchRequest,
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> ResearchStartResponse:
    try:
        # Try to pass created_by as a kwarg if the pipeline supports it;
        # fall back silently so we don't touch pipeline logic here.
        try:
            sid = start_research(
                req.task, model=req.model, max_steps=req.max_steps,
                created_by=user["user_id"],
            )
        except TypeError:
            sid = start_research(req.task, model=req.model, max_steps=req.max_steps)
    except ValueError as e:
        raise HTTPException(400, str(e))
    sess = get_session(sid)
    assert sess is not None
    log.info("research.start user_id=%s session_id=%s task=%r",
             user["user_id"], sid, req.task[:80])
    return ResearchStartResponse(
        session_id=sid,
        task=sess.task,
        model=sess.model,
        max_steps=sess.max_steps,
    )


@router.get("/{session_id}/stream")
async def stream(
    session_id: str,
    user: dict[str, Any] = Depends(require_any_authenticated),
):
    sess = get_session(session_id)
    if not sess:
        raise HTTPException(404, f"session {session_id} not found")
    return EventSourceResponse(stream_events(session_id))


@router.get("/{session_id}")
def status(
    session_id: str,
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> dict:
    sess = get_session(session_id)
    if not sess:
        raise HTTPException(404, f"session {session_id} not found")
    return {
        "session_id": sess.id,
        "task": sess.task,
        "model": sess.model,
        "max_steps": sess.max_steps,
        "done": sess.done.is_set(),
        "event_count": len(sess.history),
    }
