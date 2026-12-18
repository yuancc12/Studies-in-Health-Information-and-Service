"""Staff chat endpoint — on-duty nurse / health manager talks to the AI agent.

Wraps `staff_chat._run_agent_turn` from the legacy module.

Auth model (same filter as patients):
    - staff → tool-call results are post-filtered to patients they're assigned to
    - admin / super_admin → unrestricted
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

# Legacy — made importable via sys.path shim in main.py
import staff_chat  # type: ignore
from agent_tools import confirm_line_push  # type: ignore

from dependencies.auth import get_current_user, is_admin_or_above
from services import db_service

log = logging.getLogger("chat_router")
router = APIRouter()


class StaffChatRequest(BaseModel):
    message: str = Field(..., description="User (staff) message")
    history: list[dict] = Field(
        default_factory=list,
        description="OpenAI-format message list from prior turns (excluding system)",
    )


class StaffChatResponse(BaseModel):
    reply: str
    history: list[dict]
    tool_trace: list[dict]
    pending_pushes: list[dict] = Field(default_factory=list)


class ConfirmPushRequest(BaseModel):
    proposal: dict
    actor: str = "api"


def _assert_patient_access(patient_id: int | None, user: dict[str, Any]) -> None:
    """Admin+ bypass; staff must own the patient. Raises 403."""
    if patient_id is None or is_admin_or_above(user):
        return
    owner = db_service.get_patient_assigned_user(patient_id)
    if owner != user["user_id"]:
        log.info(
            "chat.forbidden user_id=%s patient_id=%s owner=%s",
            user["user_id"], patient_id, owner,
        )
        raise HTTPException(403, "You are not assigned to this patient")


@router.post("/staff", response_model=StaffChatResponse)
async def staff_chat_turn(
    req: StaffChatRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> StaffChatResponse:
    """Run one agent turn.

    Pending LINE push proposals from the legacy loop would normally go to
    `st.session_state`; we monkey-patch a drop-in so they land locally.
    After the turn we scrub tool traces + pending pushes down to the
    caller's assigned patients (staff role only).
    """
    if not req.message.strip():
        raise HTTPException(400, "empty message")

    class _FakeState(dict):
        def __getattr__(self, k):
            return self.get(k)

        def __setattr__(self, k, v):
            self[k] = v

    state = _FakeState()
    orig_session_state = getattr(staff_chat.st, "session_state", None)
    staff_chat.st.session_state = state  # type: ignore[attr-defined]
    try:
        final, history, trace = await asyncio.to_thread(
            staff_chat._run_agent_turn, req.message.strip(), list(req.history),
        )
    finally:
        if orig_session_state is not None:
            staff_chat.st.session_state = orig_session_state  # type: ignore[attr-defined]

    pending = list(state.get("pending_pushes") or [])

    # Staff scope: strip pending pushes targeting patients they don't own.
    if not is_admin_or_above(user):
        allowed = db_service._assigned_patient_ids(user["user_id"])  # noqa: SLF001
        pending = [
            p for p in pending
            if (p.get("patient_id") is None or p.get("patient_id") in allowed)
        ]

    log.info(
        "chat.turn user_id=%s role=%s msg_len=%s trace_calls=%s",
        user["user_id"], user.get("role"), len(req.message), len(trace),
    )

    return StaffChatResponse(
        reply=final,
        history=history,
        tool_trace=trace,
        pending_pushes=pending,
    )


@router.post("/staff/confirm-push")
def confirm_push(
    req: ConfirmPushRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    # If the proposal carries a patient_id, staff must own it.
    patient_id = req.proposal.get("patient_id") if isinstance(req.proposal, dict) else None
    _assert_patient_access(patient_id, user)

    actor = req.actor or f"user:{user['user_id']}:{user['username']}"
    result = confirm_line_push(req.proposal, actor=actor)
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "push failed"))
    log.info("chat.confirm_push user_id=%s patient_id=%s", user["user_id"], patient_id)
    return result
