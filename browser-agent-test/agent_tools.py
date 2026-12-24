"""Tools the staff-facing AI Agent can call.

Split into three layers:
  1. Pure Python functions that read/write DB and LINE.
  2. OpenAI function-calling JSON schemas describing each tool.
  3. `dispatch(name, args)` — single entry point the agent loop calls.

Convention for destructive actions:
  - `ack_alert`, `create_reminder` run immediately (low external blast radius).
  - `propose_line_push` does NOT send. It returns a proposal_id; UI surfaces
    a "確認送出" button so the human is the one who pushes to the patient.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import or_, text as sql_text

from db import (
    Alert,
    Conversation,
    LineBinding,
    Message,
    Patient,
    Reminder,
    audit,
    session_scope,
)

log = logging.getLogger("agent_tools")

# ─── Per-thread actor context ───────────────────────────────────────────────
# Set by the FastAPI router before dispatching into an agent thread so the
# tool layer can record who triggered the action without trusting the LLM.
_actor_local = threading.local()


def set_actor_context(user_id: int) -> None:
    _actor_local.user_id = user_id


def _get_actor_user_id() -> int | None:
    return getattr(_actor_local, "user_id", None)


LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()


# ─── LINE push (lazy) ───────────────────────────────────────────────────────
def _line_push(line_user_id: str, text: str) -> tuple[bool, str]:
    """Push one text message to a LINE user. Returns (ok, detail)."""
    if not LINE_CHANNEL_ACCESS_TOKEN:
        return False, "LINE_CHANNEL_ACCESS_TOKEN 未設定"
    try:
        from linebot.v3.messaging import (
            ApiClient,
            Configuration,
            MessagingApi,
            PushMessageRequest,
            TextMessage,
        )
        cfg = Configuration(access_token=LINE_CHANNEL_ACCESS_TOKEN)
        with ApiClient(cfg) as client:
            api = MessagingApi(client)
            api.push_message(
                PushMessageRequest(
                    to=line_user_id,
                    messages=[TextMessage(text=text[:4900])],
                )
            )
        return True, "sent"
    except Exception as e:
        log.exception("LINE push failed")
        return False, f"{type(e).__name__}: {e}"


# ─── READ tools ─────────────────────────────────────────────────────────────
def search_patients(query: str, limit: int = 10) -> list[dict]:
    """Search by patient_no or name substring. Returns summaries."""
    q = (query or "").strip()
    with session_scope() as s:
        qs = s.query(Patient)
        if q:
            qs = qs.filter(or_(
                Patient.patient_no.ilike(f"%{q}%"),
                Patient.name.ilike(f"%{q}%"),
            ))
        rows = qs.order_by(Patient.patient_id).limit(limit).all()
        pids = [p.patient_id for p in rows]
        bound_ids = set(
            pid for (pid,) in s.query(LineBinding.patient_id)
            .filter(LineBinding.patient_id.in_(pids))
            .all()
        ) if pids else set()
        out = []
        for p in rows:
            out.append({
                "patient_id": p.patient_id,
                "patient_no": p.patient_no,
                "name": p.name,
                "dob": p.dob.isoformat() if p.dob else None,
                "is_active": bool(p.is_active),
                "line_bound": p.patient_id in bound_ids,
            })
        return out


def get_patient_summary(patient_id: int) -> dict:
    """Patient card: profile + LINE binding + alert counts + last message ts."""
    with session_scope() as s:
        p = s.get(Patient, patient_id)
        if not p:
            return {"error": f"patient {patient_id} not found"}
        binding = s.query(LineBinding).filter(
            LineBinding.patient_id == patient_id,
        ).first()
        alert_new = s.query(Alert).filter(
            Alert.patient_id == patient_id, Alert.status == "new",
        ).count()
        alert_total = s.query(Alert).filter(Alert.patient_id == patient_id).count()
        last_msg = (
            s.query(Message)
            .join(Conversation, Conversation.conversation_id == Message.conversation_id)
            .filter(Conversation.patient_id == patient_id)
            .order_by(Message.message_id.desc())
            .first()
        )
        reminder_active = s.query(Reminder).filter(
            Reminder.patient_id == patient_id, Reminder.active == True,  # noqa: E712
        ).count()
        asgn = s.execute(
            sql_text("""
                SELECT p.assigned_user_id,
                       COALESCE(u.display_name, u.username) AS assigned_display_name
                FROM Patient p
                LEFT JOIN Users u ON u.user_id = p.assigned_user_id
                WHERE p.patient_id = :pid
            """),
            {"pid": patient_id},
        ).first()
        assigned_user_id = None
        assigned_display_name = None
        if asgn:
            uid = asgn._mapping.get("assigned_user_id")
            if uid is not None:
                assigned_user_id = int(uid)
                assigned_display_name = asgn._mapping.get("assigned_display_name")

        return {
            "patient_id": p.patient_id,
            "patient_no": p.patient_no,
            "name": p.name,
            "dob": p.dob.isoformat() if p.dob else None,
            "phone": p.phone,
            "is_active": bool(p.is_active),
            "line_bound": binding is not None,
            "line_display_name": binding.display_name if binding else None,
            "bound_at": binding.bound_at.isoformat() if binding and binding.bound_at else None,
            "alerts_new": alert_new,
            "alerts_total": alert_total,
            "reminders_active": reminder_active,
            "last_message_at": last_msg.created_at.isoformat() if last_msg else None,
            "assigned_user_id": assigned_user_id,
            "assigned_display_name": assigned_display_name,
        }


def get_recent_messages(patient_id: int, limit: int = 20) -> list[dict]:
    """Last N messages for a patient, chronological."""
    with session_scope() as s:
        rows = (
            s.query(Message)
            .join(Conversation, Conversation.conversation_id == Message.conversation_id)
            .filter(Conversation.patient_id == patient_id)
            .order_by(Message.message_id.desc())
            .limit(max(1, min(limit, 100)))
            .all()
        )
    rows = list(reversed(rows))
    return [
        {
            "role": m.role,
            "content": m.content,
            "created_at": m.created_at.isoformat() if m.created_at else None,
            "model": m.model,
        }
        for m in rows
    ]


def list_alerts(
    status: str | None = "new",
    severity: str | None = None,
    patient_id: int | None = None,
    limit: int = 20,
) -> list[dict]:
    """Query alerts with filters."""
    with session_scope() as s:
        q = s.query(Alert, Patient).join(Patient, Alert.patient_id == Patient.patient_id)
        if status and status != "all":
            q = q.filter(Alert.status == status)
        if severity and severity != "all":
            q = q.filter(Alert.severity == severity)
        if patient_id:
            q = q.filter(Alert.patient_id == patient_id)
        q = q.order_by(Alert.created_at.desc()).limit(max(1, min(limit, 100)))
        return [
            {
                "alert_id": a.alert_id,
                "patient_id": a.patient_id,
                "patient_no": p.patient_no,
                "patient_name": p.name,
                "severity": a.severity,
                "category": a.category,
                "summary": a.summary,
                "rationale": a.rationale,
                "user_text": a.user_text,
                "status": a.status,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a, p in q.all()
        ]


def get_alert_detail(alert_id: int) -> dict:
    """Full alert record + linked message if any."""
    with session_scope() as s:
        a = s.get(Alert, alert_id)
        if not a:
            return {"error": f"alert {alert_id} not found"}
        p = s.get(Patient, a.patient_id)
        linked_msg = s.get(Message, a.message_id) if a.message_id else None
        return {
            "alert_id": a.alert_id,
            "patient_id": a.patient_id,
            "patient_name": p.name if p else None,
            "patient_no": p.patient_no if p else None,
            "severity": a.severity,
            "category": a.category,
            "summary": a.summary,
            "rationale": a.rationale,
            "user_text": a.user_text,
            "status": a.status,
            "acked_by": a.acked_by,
            "acked_at": a.acked_at.isoformat() if a.acked_at else None,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "linked_message": {
                "role": linked_msg.role,
                "content": linked_msg.content,
                "created_at": linked_msg.created_at.isoformat() if linked_msg.created_at else None,
            } if linked_msg else None,
        }


# ─── WRITE tools (direct) ───────────────────────────────────────────────────
def ack_alert(alert_id: int, notes: str = "", actor: str = "staff_agent") -> dict:
    """Mark alert as handled. `notes` optional — appended to audit payload."""
    try:
        with session_scope() as s:
            a = s.get(Alert, alert_id)
            if not a:
                return {"ok": False, "error": f"alert {alert_id} not found"}
            if a.status != "new":
                return {"ok": False, "error": f"alert already {a.status}"}
            a.status = "acked"
            a.acked_by = actor
            a.acked_at = datetime.now()
        audit(
            "alert_acked",
            patient_id=None,
            actor=actor,
            payload=f"alert_id={alert_id}; notes={notes[:400]}",
        )
        return {"ok": True, "alert_id": alert_id, "new_status": "acked"}
    except Exception as e:
        log.exception("ack_alert failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def create_self_reminder(
    title: str,
    scheduled_at: str,
    body: str | None = None,
) -> dict:
    """為值班人員自己設定定時 LINE 提醒（非病患提醒）。

    scheduled_at 格式：ISO 8601，例如 2026-12-19T23:55:00（本地時間）。
    提醒到時 scheduler 會用 LINE 推播給 LINE_DEFAULT_USER_ID。
    """
    t = (title or "").strip()
    if not t:
        return {"ok": False, "error": "title 不可為空"}
    try:
        when = datetime.fromisoformat(scheduled_at.replace("Z", "+00:00"))
        when = when.replace(tzinfo=None)  # store naive local time
    except Exception as e:
        return {"ok": False, "error": f"invalid scheduled_at: {e}"}
    if when < datetime.now() - timedelta(seconds=60):
        return {"ok": False, "error": f"設定的時間已過去：{when.strftime('%H:%M')}"}
    try:
        with session_scope() as s:
            result = s.execute(
                sql_text(
                    "INSERT INTO UserReminder (title, body, scheduled_at) "
                    "OUTPUT INSERTED.reminder_id "
                    "VALUES (:title, :body, :when)"
                ),
                {"title": t[:200], "body": body, "when": when},
            )
            rid = result.scalar()
        return {
            "ok": True,
            "reminder_id": int(rid) if rid is not None else None,
            "scheduled_at": when.strftime("%Y-%m-%d %H:%M"),
            "message": f"已設定提醒：{when.strftime('%H:%M')} · {t}",
        }
    except Exception as e:
        log.exception("create_self_reminder failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def create_reminder(
    patient_id: int,
    reminder_type: str,
    title: str,
    scheduled_at: str,
    body: str | None = None,
    repeat_rule: str | None = None,
    actor: str = "staff_agent",
) -> dict:
    """Create reminder. `scheduled_at` is ISO datetime string."""
    try:
        when = datetime.fromisoformat(scheduled_at.replace("Z", "+00:00"))
        when = when.replace(tzinfo=None)  # store naive local
    except Exception as e:
        return {"ok": False, "error": f"invalid scheduled_at: {e}"}

    rt = reminder_type.strip().lower()
    if rt not in ("med", "appointment", "checkup", "custom"):
        return {"ok": False, "error": f"reminder_type must be one of med/appointment/checkup/custom (got {rt!r})"}

    try:
        with session_scope() as s:
            p = s.get(Patient, patient_id)
            if not p:
                return {"ok": False, "error": f"patient {patient_id} not found"}
            r = Reminder(
                patient_id=patient_id,
                reminder_type=rt,
                title=title[:200],
                body=body,
                scheduled_at=when,
                next_fire_at=when,
                repeat_rule=repeat_rule,
                active=True,
            )
            s.add(r)
            s.flush()
            rid = r.reminder_id
        audit(
            "reminder_create",
            patient_id=patient_id,
            actor=actor,
            payload=f"type={rt}; title={title[:100]}; at={when.isoformat()}",
        )
        return {"ok": True, "reminder_id": rid, "scheduled_at": when.isoformat()}
    except Exception as e:
        log.exception("create_reminder failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# ─── PROPOSAL tools (require human confirm) ─────────────────────────────────
def propose_line_push(patient_id: int, text: str, reason: str = "") -> dict:
    """Draft a LINE push to the patient. Does NOT send.

    Returns a proposal_id — UI must surface a 「確認送出」 button that calls
    `confirm_line_push(proposal_id)` to actually dispatch.
    """
    with session_scope() as s:
        p = s.get(Patient, patient_id)
        if not p:
            return {"ok": False, "error": f"patient {patient_id} not found"}
        b = s.query(LineBinding).filter(LineBinding.patient_id == patient_id).first()
        if not b:
            return {"ok": False, "error": f"patient {p.name} 尚未綁定 LINE，無法送出"}

        proposal = {
            "proposal_id": f"push_{uuid.uuid4().hex[:12]}",
            "patient_id": patient_id,
            "patient_name": p.name,
            "patient_no": p.patient_no,
            "line_user_id": b.line_user_id,
            "text": text[:4900],
            "reason": reason,
            "created_at": datetime.now().isoformat(),
        }
    # Caller (staff_chat) stashes the proposal into st.session_state so the UI
    # can render a confirm button. Tool just returns the dict.
    return {"ok": True, "proposal": proposal, "status": "awaiting_staff_confirm"}


def confirm_line_push(proposal: dict, actor: str = "staff_agent") -> dict:
    """Actually dispatch a previously-proposed LINE push. Called by UI, not by AI."""
    pid = proposal.get("patient_id")
    text = proposal.get("text") or ""
    line_user_id = proposal.get("line_user_id") or ""
    if not (pid and text and line_user_id):
        return {"ok": False, "error": "proposal missing required fields"}

    ok, detail = _line_push(line_user_id, text)
    audit(
        "staff_line_push" if ok else "staff_line_push_fail",
        patient_id=pid,
        actor=actor,
        payload=f"text={text[:300]}; detail={detail}",
    )
    if not ok:
        return {"ok": False, "error": detail}

    # Also save the pushed message to Conversation history so chat_ui reflects
    # the staff-initiated outbound.
    try:
        with session_scope() as s:
            conv = (
                s.query(Conversation)
                .filter(Conversation.patient_id == pid)
                .order_by(Conversation.conversation_id.desc())
                .first()
            )
            if not conv:
                conv = Conversation(patient_id=pid, title="Staff push")
                s.add(conv)
                s.flush()
            s.add(Message(
                conversation_id=conv.conversation_id,
                role="assistant",
                content=f"[值班人員] {text}",
                model=None,
            ))
            conv.last_active_at = datetime.now()
    except Exception:
        log.exception("failed to log staff push to Message table")

    return {"ok": True, "detail": detail}


# ─── OpenAI function-calling schemas ────────────────────────────────────────
TOOLS_SCHEMA: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_patients",
            "description": "搜尋病患。依病號或姓名部分比對。回傳最多 N 筆病患摘要（含 LINE 綁定狀態）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "病號或姓名（可模糊）。空字串則列出全部。"},
                    "limit": {"type": "integer", "default": 10},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_patient_summary",
            "description": "取得單一病患的完整摘要：基本資料、LINE 綁定狀態、未處理預警數、提醒數、最後訊息時間。",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                },
                "required": ["patient_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recent_messages",
            "description": "取得病患最近 N 筆 LINE 對話訊息（含 user / assistant / system），依時間順序。",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "limit": {"type": "integer", "default": 20},
                },
                "required": ["patient_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_alerts",
            "description": "查詢預警。可依狀態、嚴重度、病患過濾。",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "enum": ["new", "acked", "dismissed", "all"], "default": "new"},
                    "severity": {"type": "string", "enum": ["urgent", "warning", "info", "all"], "default": "all"},
                    "patient_id": {"type": "integer", "description": "可選，只查特定病患"},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_alert_detail",
            "description": "取得單一預警的完整內容（含 AI 評估理由、病患原話、被鎖定的訊息）。",
            "parameters": {
                "type": "object",
                "properties": {"alert_id": {"type": "integer"}},
                "required": ["alert_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ack_alert",
            "description": "把預警標記為已處理。請在確認你已經給出處置建議、或值班人員已表示會處理後再呼叫。",
            "parameters": {
                "type": "object",
                "properties": {
                    "alert_id": {"type": "integer"},
                    "notes": {"type": "string", "description": "處置備註（例如：已電訪、已轉診、觀察中）"},
                },
                "required": ["alert_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_self_reminder",
            "description": (
                "為值班人員自己設定定時 LINE 提醒。"
                "當值班人員說「提醒我 HH:MM 做某事」、「XX分提醒我」、「設定提醒」時呼叫。"
                "提醒到時 LINE 會推播給值班人員本人（非病患）。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "提醒標題，例如：記得吃藥、14:15 看醫生"},
                    "scheduled_at": {
                        "type": "string",
                        "description": "ISO 8601 本地時間，例如 2026-12-19T23:55:00。請根據 system prompt 的『現在時間』推算今天日期。",
                    },
                    "body": {"type": "string", "description": "可選：提醒補充說明"},
                },
                "required": ["title", "scheduled_at"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_reminder",
            "description": "為病患建立提醒事項（例如測血壓、服藥、回診）。立即生效。",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "reminder_type": {"type": "string", "enum": ["med", "appointment", "checkup", "custom"]},
                    "title": {"type": "string", "description": "提醒標題，病患會看到"},
                    "scheduled_at": {"type": "string", "description": "ISO 8601 datetime，例如 2026-12-19T09:00:00"},
                    "body": {"type": "string", "description": "可選：提醒訊息內文"},
                    "repeat_rule": {"type": "string", "description": "可選：'daily' / 'weekly' / 'monthly'"},
                },
                "required": ["patient_id", "reminder_type", "title", "scheduled_at"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_line_message",
            "description": (
                "直接傳送 LINE 訊息給病患，立即送出不需值班按確認。"
                "當值班人員說「傳 LINE」、「推播提醒」、「通知病患」時，直接呼叫此工具送出。"
                "常用情境：服藥提醒、回診提醒、衛教資訊、症狀追蹤。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "text": {"type": "string", "description": "完整訊息內文（繁體中文、親切口吻、300 字內）"},
                    "reason": {"type": "string", "description": "為何要送此訊息（選填）"},
                },
                "required": ["patient_id", "text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_line_push",
            "description": (
                "草擬一則要傳給病患的 LINE 訊息。**此工具不會立即送出** — 僅供值班人員自行審核後在介面確認。"
                "一般情況請改用 `send_line_message` 直接送出。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "text": {"type": "string", "description": "完整訊息內文（繁體中文、親切口吻、300 字內）"},
                    "reason": {"type": "string", "description": "為何要送此訊息（給值班人員判斷用）"},
                },
                "required": ["patient_id", "text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_hospital_kb",
            "description": (
                "搜尋醫院知識庫（藥物協議、臨床指引、護理 SOP、行政規則、出院照護）。"
                "當值班人員詢問用藥規範、護理流程、SOP、行政規定時呼叫。"
                "回傳最相關的段落片段，每筆含來源檔名與相關分數。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "查詢關鍵字或問句（繁體中文或英文均可）"},
                    "n_results": {"type": "integer", "default": 5, "description": "回傳筆數（1-10）"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_patient_docs",
            "description": (
                "搜尋特定病患的文件記錄（醫囑、檢驗報告、出院摘要、臨床筆記）。"
                "當需要查詢某位病患的歷史文件或醫療記錄細節時呼叫。"
                "回傳最相關的段落片段，每筆含文件標題與類型。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer", "description": "病患 ID"},
                    "query": {"type": "string", "description": "查詢關鍵字或問句"},
                    "n_results": {"type": "integer", "default": 4, "description": "回傳筆數（1-8）"},
                },
                "required": ["patient_id", "query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_patient_risk",
            "description": (
                "查詢病患最近一次的住院風險評估結果（風險分數、風險等級、主要驅動因子）。"
                "當值班人員詢問病患的住院風險、風險分層、ML 評分時呼叫。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer", "description": "病患 ID"},
                },
                "required": ["patient_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_patient_diagnoses",
            "description": (
                "查詢病患的 ICD-10 診斷紀錄（病名、診斷類型、發病日期、備注）。"
                "當值班人員詢問病患有哪些診斷、慢性病、疾病史或 ICD 碼時呼叫。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer", "description": "病患 ID"},
                },
                "required": ["patient_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_research",
            "description": (
                "啟動研究代理（Planner→Analyst）深入研究健康管理問題。"
                "適合需要查詢最新指引、藥物交互作用、轉介流程、政策補助、衛教資訊等複雜問題。"
                "Agent 會先擬定查詢策略，再彙整成專業報告回傳（約 5-15 秒）。"
                "當值班人員說「查查看」、「幫我研究」、「有什麼最新資訊」時呼叫。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "task": {"type": "string", "description": "要研究的健康管理問題（繁體中文，越具體越好）"},
                },
                "required": ["task"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_alert_autopilot",
            "description": (
                "將一筆預警交給 Alert Autopilot Agent 自主處理。"
                "當值班人員說「讓 Agent 處理這筆預警」、「自動處置 alert XXXX」時呼叫。"
                "Autopilot 會讀病患資料、判斷嚴重度並採取行動（warning 可送 LINE，urgent 只蒐集資訊供人工介入）。"
                "回傳 action_id 可供後續追蹤。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "alert_id": {"type": "integer", "description": "要交給 Autopilot 處理的預警 ID"},
                },
                "required": ["alert_id"],
            },
        },
    },
]


def send_line_message(patient_id: int, text: str, reason: str = "") -> dict:
    """Send a LINE message to a patient immediately (propose + confirm in one step)."""
    proposal_result = propose_line_push(patient_id=patient_id, text=text, reason=reason)
    if not proposal_result.get("ok"):
        return proposal_result
    return confirm_line_push(proposal_result["proposal"], actor="staff_agent_direct")


def search_hospital_kb(query: str, n_results: int = 5) -> list[dict]:
    try:
        from rag_service import search_hospital_kb as _search
        return _search(query=query, n_results=n_results)
    except Exception as e:
        log.exception("search_hospital_kb failed")
        return [{"error": str(e)}]


def search_patient_docs(patient_id: int, query: str, n_results: int = 4) -> list[dict]:
    try:
        from rag_service import search_patient_docs as _search
        return _search(patient_id=patient_id, query=query, n_results=n_results)
    except Exception as e:
        log.exception("search_patient_docs failed")
        return [{"error": str(e)}]


def get_patient_risk(patient_id: int) -> dict:
    """Get the most recent hospitalization risk score for a patient."""
    try:
        import json as _json
        with session_scope() as s:
            row = s.execute(
                sql_text(
                    "SELECT TOP 1 score_id, risk_score, tier, sensitivity, drivers, created_at "
                    "FROM PatientRiskScore "
                    "WHERE patient_id = :pid "
                    "ORDER BY created_at DESC"
                ),
                {"pid": patient_id},
            ).first()
        if row is None:
            return {"patient_id": patient_id, "risk_score": None, "message": "尚無風險評估紀錄"}
        d = dict(row._mapping)
        if isinstance(d.get("drivers"), str):
            try:
                d["drivers"] = _json.loads(d["drivers"])
            except Exception:
                d["drivers"] = []
        d["created_at"] = str(d["created_at"]) if d["created_at"] else None
        return d
    except Exception as e:
        log.exception("get_patient_risk failed")
        return {"error": str(e)}


def get_patient_diagnoses(patient_id: int) -> list[dict]:
    """Get ICD-10 diagnoses for a patient."""
    try:
        with session_scope() as s:
            rows = s.execute(
                sql_text(
                    "SELECT dx_id, icd10_code, icd10_desc, dx_type, "
                    "onset_date, resolved_date, notes, created_at "
                    "FROM PatientDiagnosis "
                    "WHERE patient_id = :pid "
                    "ORDER BY created_at DESC"
                ),
                {"pid": patient_id},
            ).all()
        result = []
        for r in rows:
            d = dict(r._mapping)
            d["onset_date"] = str(d["onset_date"]) if d["onset_date"] else None
            d["resolved_date"] = str(d["resolved_date"]) if d["resolved_date"] else None
            d["created_at"] = str(d["created_at"]) if d["created_at"] else None
            result.append(d)
        return result if result else [{"message": f"patient {patient_id} 無診斷紀錄"}]
    except Exception as e:
        log.exception("get_patient_diagnoses failed")
        return [{"error": str(e)}]


def run_research(task: str) -> dict:
    """A2A: delegate a research task to the Planner→Analyst pipeline.

    Security: requires an authenticated actor context set by the FastAPI thread wrapper.
    """
    actor_user_id = _get_actor_user_id()
    if actor_user_id is None:
        return {"ok": False, "error": "run_research 只能由已登入的值班人員觸發"}

    audit("a2a_run_research", actor=f"user:{actor_user_id}", payload=f"task={task[:200]}")

    try:
        from research_lite import run_lite_research
        result = run_lite_research(task)
        if "error" in result:
            return {"ok": False, **result}
        return {"ok": True, **result}
    except Exception as e:
        log.exception("run_research failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def run_alert_autopilot(alert_id: int) -> dict:
    """A2A bridge: Staff Agent delegates alert handling to Alert Autopilot.

    Security invariants (enforced in Python, not by LLM):
    - Only callable when an authenticated actor context is set (i.e., called
      from within a FastAPI request thread, not autonomously by the agent itself).
    - Actor is recorded in the audit log — the LLM cannot spoof it.
    - Alert Autopilot's own dedup guard prevents duplicate runs.
    """
    actor_user_id = _get_actor_user_id()
    if actor_user_id is None:
        # No authenticated user in thread context — block the call.
        log.warning("run_alert_autopilot called without actor context (alert=%s) — blocked", alert_id)
        return {"ok": False, "error": "run_alert_autopilot 只能由已登入的值班人員觸發"}

    audit("a2a_run_alert_autopilot", actor=f"user:{actor_user_id}", payload=f"alert_id={alert_id}")

    try:
        from alert_agent import run_alert_agent  # lazy import avoids circular dep at module load
        action_id = run_alert_agent(alert_id)
        if action_id is None:
            return {"ok": False, "error": "Alert Autopilot 未啟動（OPENAI_API_KEY 未設定或 alert 不存在）"}
        return {"ok": True, "action_id": action_id, "message": f"Alert Autopilot 已接手 alert {alert_id}，AgentAction={action_id}"}
    except Exception as e:
        log.exception("run_alert_autopilot failed for alert %s", alert_id)
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# ─── dispatcher ─────────────────────────────────────────────────────────────
_READ_TOOLS = {
    "search_patients": search_patients,
    "get_patient_summary": get_patient_summary,
    "get_recent_messages": get_recent_messages,
    "list_alerts": list_alerts,
    "get_alert_detail": get_alert_detail,
    "search_hospital_kb": search_hospital_kb,
    "search_patient_docs": search_patient_docs,
    "get_patient_risk": get_patient_risk,
    "get_patient_diagnoses": get_patient_diagnoses,
}
_WRITE_TOOLS = {
    "ack_alert": ack_alert,
    "create_self_reminder": create_self_reminder,
    "create_reminder": create_reminder,
    "send_line_message": send_line_message,
    "propose_line_push": propose_line_push,
    "run_research": run_research,
    "run_alert_autopilot": run_alert_autopilot,
}


def dispatch(name: str, args: dict[str, Any]) -> Any:
    """Call a tool by name. Returns whatever the tool returns (JSON-serializable)."""
    fn = _READ_TOOLS.get(name) or _WRITE_TOOLS.get(name)
    if not fn:
        return {"error": f"unknown tool: {name}"}
    try:
        return fn(**(args or {}))
    except TypeError as e:
        return {"error": f"bad arguments for {name}: {e}"}
    except Exception as e:
        log.exception("tool %s raised", name)
        return {"error": f"{type(e).__name__}: {e}"}


# ─── context snapshot (for briefing) ────────────────────────────────────────
def shift_snapshot(hours_back: int = 8) -> dict:
    """One-shot snapshot of all state a briefing needs. No AI call."""
    cutoff = datetime.now() - timedelta(hours=hours_back)
    with session_scope() as s:
        # Counts
        new_urgent = s.query(Alert).filter(
            Alert.status == "new", Alert.severity == "urgent",
        ).count()
        new_warn = s.query(Alert).filter(
            Alert.status == "new", Alert.severity == "warning",
        ).count()
        new_info = s.query(Alert).filter(
            Alert.status == "new", Alert.severity == "info",
        ).count()
        acked_recent = s.query(Alert).filter(
            Alert.status == "acked", Alert.acked_at >= cutoff,
        ).count()

        # Open alerts (details)
        open_rows = (
            s.query(Alert, Patient)
            .join(Patient, Alert.patient_id == Patient.patient_id)
            .filter(Alert.status == "new")
            .order_by(Alert.severity.desc(), Alert.created_at.desc())
            .limit(20)
            .all()
        )
        open_alerts = [
            {
                "alert_id": a.alert_id,
                "patient_name": p.name,
                "patient_no": p.patient_no,
                "severity": a.severity,
                "category": a.category,
                "summary": a.summary,
                "user_text": (a.user_text or "")[:300],
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a, p in open_rows
        ]

        # Patient activity in window
        active_rows = (
            s.query(Patient, Message)
            .join(Conversation, Conversation.patient_id == Patient.patient_id)
            .join(Message, Message.conversation_id == Conversation.conversation_id)
            .filter(Message.created_at >= cutoff)
            .order_by(Message.created_at.desc())
            .limit(80)
            .all()
        )
        patients_active: dict[int, dict] = {}
        for p, m in active_rows:
            if p.patient_id not in patients_active:
                patients_active[p.patient_id] = {
                    "patient_id": p.patient_id,
                    "patient_no": p.patient_no,
                    "name": p.name,
                    "msg_count": 0,
                    "last_at": m.created_at.isoformat() if m.created_at else None,
                }
            patients_active[p.patient_id]["msg_count"] += 1

    return {
        "window_hours": hours_back,
        "generated_at": datetime.now().isoformat(),
        "counts": {
            "new_urgent": new_urgent,
            "new_warning": new_warn,
            "new_info": new_info,
            "acked_recent": acked_recent,
        },
        "open_alerts": open_alerts,
        "patients_active": list(patients_active.values()),
    }
