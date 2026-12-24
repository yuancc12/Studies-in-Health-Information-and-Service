"""Staff chat endpoint — on-duty nurse / health manager talks to the AI agent.

Wraps `staff_chat._run_agent_turn` from the legacy module.

Auth model (same filter as patients):
    - staff → tool-call results are post-filtered to patients they're assigned to
    - admin / super_admin → unrestricted
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

# Legacy — made importable via sys.path shim in main.py
import staff_chat  # type: ignore
from agent_tools import confirm_line_push, set_actor_context  # type: ignore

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
    uid = user["user_id"]

    def _run_with_context():
        set_actor_context(uid)
        return staff_chat._run_agent_turn(req.message.strip(), list(req.history))

    try:
        final, history, trace = await asyncio.to_thread(_run_with_context)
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


class DecideRequest(BaseModel):
    message: str = Field(..., max_length=4000)


class DecideResponse(BaseModel):
    mode: str  # "direct" | "research"
    reason: str


_DECIDE_SYSTEM = (
    "你是一個路由決策器，幫助台灣的健康管理師判斷問題該怎麼回答。"
    "輸出 JSON：{\"mode\": \"direct\"|\"research\", \"reason\": \"<一句中文理由，≤30字>\"}。\n"
    "選 \"research\"（啟動瀏覽器上網查）當問題符合下列任一條件：\n"
    "  - 提到具名醫院、診所、機構（如台大、馬偕、榮總、長庚、衛生所等）\n"
    "  - 轉院、轉診、會診、出院後至特定機構的辦理流程或申請方式\n"
    "  - 最新政策、公告、補助、健保給付、藥價、核准藥物\n"
    "  - 時效性資料（掛號方式、門診時間、疫情公告）\n"
    "  - 使用者明確要求「搜尋」「查最新」「上網查」\n"
    "選 \"direct\"（直接回答，不開瀏覽器）僅當問題可完全用既有知識回答且不涉及特定機構：\n"
    "  - 一般衛教、症狀判讀、藥物常識（無具名機構）\n"
    "  - 本系統內的病患/預警/交班查詢（工具呼叫處理）\n"
    "  - 閒聊、問候。\n"
    "有疑慮時傾向選 \"research\"。請嚴格輸出合法 JSON，不要加其他文字。"
)


@router.post("/decide", response_model=DecideResponse)
def decide(
    req: DecideRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> DecideResponse:
    """Classify whether the user's turn needs web research or direct chat."""
    msg = req.message.strip()
    if not msg:
        raise HTTPException(400, "empty message")

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        # Fail-open: default to direct so chat still works without key
        return DecideResponse(mode="direct", reason="未設定 API key，先直接回答")

    try:
        from openai import OpenAI

        oai = OpenAI(api_key=api_key)
        resp = oai.chat.completions.create(
            model=os.getenv("DECIDE_MODEL", "gpt-4o-mini"),
            messages=[
                {"role": "system", "content": _DECIDE_SYSTEM},
                {"role": "user", "content": msg},
            ],
            temperature=0,
            max_tokens=150,
            response_format={"type": "json_object"},
        )
        raw = (resp.choices[0].message.content or "").strip()
        data = json.loads(raw)
        mode = data.get("mode", "direct")
        reason = (data.get("reason") or "").strip()[:60] or "未提供理由"
        if mode not in ("direct", "research"):
            mode = "direct"
        log.info(
            "chat.decide user_id=%s mode=%s reason=%r",
            user["user_id"], mode, reason[:40],
        )
        return DecideResponse(mode=mode, reason=reason)
    except Exception as e:
        log.exception("chat.decide failed")
        # Fail-open to direct so the user can still get an answer.
        return DecideResponse(mode="direct", reason=f"判斷失敗（{type(e).__name__}），先直接回答")


@router.post("/staff/confirm-push")
def confirm_push(
    req: ConfirmPushRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    # If the proposal carries a patient_id, staff must own it.
    patient_id = req.proposal.get("patient_id") if isinstance(req.proposal, dict) else None
    _assert_patient_access(patient_id, user)

    # Re-validate line_user_id against DB to prevent LINE user ID spoofing
    if patient_id and isinstance(req.proposal, dict):
        claimed_line_id = req.proposal.get("line_user_id")
        if claimed_line_id:
            from db import LineBinding, session_scope  # type: ignore
            with session_scope() as s:
                binding = s.query(LineBinding).filter(
                    LineBinding.patient_id == patient_id
                ).first()
            db_line_id = binding.line_user_id if binding else None
            if db_line_id != claimed_line_id:
                log.warning(
                    "chat.confirm_push line_user_id mismatch user_id=%s patient_id=%s",
                    user["user_id"], patient_id,
                )
                raise HTTPException(403, "LINE binding mismatch")

    actor = req.actor or f"user:{user['user_id']}:{user['username']}"
    result = confirm_line_push(req.proposal, actor=actor)
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "push failed"))
    log.info("chat.confirm_push user_id=%s patient_id=%s", user["user_id"], patient_id)
    return result
