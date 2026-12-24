"""Alert Autopilot — 自主 agent，收到 Alert 後自動處置。

觸發：webhook.py 的 classifier 寫完 Alert row 後，fire-and-forget 呼叫
`run_alert_agent(alert_id)`。

Agent 根據 severity 決定行動風格：
  - urgent  → 只蒐集資訊 + 建議，**不自動對病患送 LINE**（真人該介入）。
  - warning → 可自主送 LINE 關心追問、建提醒、必要時 ack。
  - info    → 通常留 note + ack。

每一步 tool 呼叫 + AI 當下的 rationale 都寫進 AgentAction.trace。
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from typing import Any

from openai import OpenAI

from agent_tools import (
    _line_push,
    ack_alert,
    create_reminder,
    get_alert_detail,
    get_patient_summary,
    get_recent_messages,
    list_alerts,
    search_hospital_kb,
    search_patients,
)
from db import AgentAction, Conversation, LineBinding, Message, Patient, audit, session_scope

log = logging.getLogger("alert_agent")


AGENT_MODEL = (
    os.getenv("ALERT_AGENT_MODEL", "").strip()
    or os.getenv("STAFF_AGENT_MODEL", "").strip()
    or "gpt-6-luna"
)

MAX_ITERATIONS = 10


# ─── autonomous LINE push (NO proposal step — this is the agent, not staff) ──
def send_line_direct(patient_id: int, text: str, reason: str = "") -> dict:
    """Agent-side autonomous LINE push. Logged to Message table + audit log."""
    try:
        with session_scope() as s:
            p = s.get(Patient, patient_id)
            if not p:
                return {"ok": False, "error": f"patient {patient_id} not found"}
            b = s.query(LineBinding).filter(LineBinding.patient_id == patient_id).first()
            if not b:
                return {"ok": False, "error": f"patient {p.name} 尚未綁定 LINE"}
            line_user_id = b.line_user_id
    except Exception as e:
        return {"ok": False, "error": f"DB lookup failed: {e}"}

    ok, detail = _line_push(line_user_id, text)
    audit(
        "agent_line_push" if ok else "agent_line_push_fail",
        patient_id=patient_id,
        actor="alert_agent",
        payload=f"reason={reason[:200]}; text={text[:300]}; detail={detail}",
    )
    if not ok:
        return {"ok": False, "error": detail}

    # Log to Message history so chat_ui reflects it
    try:
        with session_scope() as s:
            conv = (
                s.query(Conversation)
                .filter(Conversation.patient_id == patient_id)
                .order_by(Conversation.conversation_id.desc())
                .first()
            )
            if not conv:
                conv = Conversation(patient_id=patient_id, title="Agent outbound")
                s.add(conv)
                s.flush()
            s.add(Message(
                conversation_id=conv.conversation_id,
                role="assistant",
                content=f"[🧠 Autopilot] {text}",
                model=AGENT_MODEL,
            ))
            conv.last_active_at = datetime.now()
    except Exception:
        log.exception("failed to log agent push to Message")

    return {"ok": True, "detail": detail}


# ─── Tool schemas (agent-specific — note send_line_message is DIRECT) ───────
AGENT_TOOLS_SCHEMA: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "get_patient_summary",
            "description": "查病患摘要（姓名、綁定狀態、預警數、最後對話時間）。",
            "parameters": {
                "type": "object",
                "properties": {"patient_id": {"type": "integer"}},
                "required": ["patient_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recent_messages",
            "description": "取得病患最近 N 筆對話紀錄，用於了解病情脈絡。",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "limit": {"type": "integer", "default": 15},
                },
                "required": ["patient_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_alerts",
            "description": "查該病患的其他預警紀錄（看是否重複事件）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "status": {"type": "string", "default": "all"},
                    "limit": {"type": "integer", "default": 10},
                },
                "required": ["patient_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_line_message",
            "description": (
                "**自主送 LINE 訊息給病患**。使用時機：追問症狀、送衛教、提醒等。"
                "⚠️ 若預警為 urgent（急症），請勿用此工具 — urgent 必須真人電訪，"
                "你只需做資訊整理與建議，別代替醫療人員聯絡病患。"
                "warning 等級則可使用此工具做關心式追問。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "text": {"type": "string", "description": "訊息內文（繁中、親切、200 字內）"},
                    "reason": {"type": "string", "description": "為何送這則訊息"},
                },
                "required": ["patient_id", "text", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_reminder",
            "description": "為病患建立後續提醒（例如：明天早上提醒量血壓）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "reminder_type": {"type": "string", "enum": ["med", "appointment", "checkup", "custom"]},
                    "title": {"type": "string"},
                    "scheduled_at": {"type": "string", "description": "ISO datetime"},
                    "body": {"type": "string"},
                    "repeat_rule": {"type": "string"},
                },
                "required": ["patient_id", "reminder_type", "title", "scheduled_at"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ack_alert",
            "description": (
                "把預警標記為已處理。使用時機：你已經完成處置（送了 LINE、建了提醒）"
                "且認為可以關案時。urgent 等級通常**不應**自行 ack — 留給真人處理。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "alert_id": {"type": "integer"},
                    "notes": {"type": "string", "description": "處置備註"},
                },
                "required": ["alert_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_hospital_kb",
            "description": (
                "搜尋醫院知識庫（藥物協議、臨床指引、護理 SOP、行政規則）。"
                "當需要查核某症狀的護理流程、藥物使用規範或臨床指引時呼叫。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "查詢關鍵字或問句（繁體中文或英文均可）"},
                    "n_results": {"type": "integer", "default": 4, "description": "回傳筆數（1-8）"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": (
                "完成本次 agent 執行。用這個工具提交最終總結給值班人員（簡短：你做了什麼、為什麼、"
                "值班還需要做什麼）。這是最後一個動作。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "給值班人員的總結（繁中、條列、200 字內）"},
                    "needs_human_followup": {"type": "boolean", "description": "值班是否還需人工介入"},
                },
                "required": ["summary", "needs_human_followup"],
            },
        },
    },
]


# ─── Agent dispatch (this set is different from agent_tools.dispatch) ───────
_AGENT_TOOLS = {
    "get_patient_summary": get_patient_summary,
    "get_recent_messages": get_recent_messages,
    "list_alerts": list_alerts,
    "send_line_message": send_line_direct,
    "create_reminder": create_reminder,
    "ack_alert": ack_alert,
    "search_hospital_kb": search_hospital_kb,
    # finish is handled inline in the loop, not via dispatch
}


def _agent_dispatch(name: str, args: dict[str, Any]) -> Any:
    fn = _AGENT_TOOLS.get(name)
    if not fn:
        return {"error": f"unknown agent tool: {name}"}
    try:
        return fn(**(args or {}))
    except TypeError as e:
        return {"error": f"bad arguments for {name}: {e}"}
    except Exception as e:
        log.exception("agent tool %s raised", name)
        return {"error": f"{type(e).__name__}: {e}"}


# ─── system prompt ──────────────────────────────────────────────────────────
AGENT_SYSTEM_PROMPT = """你是 HealthAgent 的「預警自動處置 Agent」，被觸發的時機是系統剛偵測到一筆新預警。

你的任務：
1. 讀清楚預警內容 + 病患歷史 + 最近對話。
2. 判斷實際風險（AI 分類可能過度緊張或遺漏）。
3. **自主採取行動**：送 LINE 追問、建提醒、必要時 ack。
4. 呼叫 `finish` 工具交出總結給值班人員。

**嚴重度決定你的行動風格**：
- urgent（急症）：**絕對不要自己送 LINE 聯絡病患** — 緊急情況必須真人電訪。你只做：蒐集資訊 → 評估 → 用 finish 給出明確建議（「建議立刻電訪確認 XX」）→ 不要 ack。
- warning（注意）：你可以主動送 LINE 關心追問（例如「阿伯剛剛提到頭暈，請問現在還有嗎？有沒有量血壓？」），必要時建提醒。送完等回應 → 用 finish 說明做了什麼。可以 ack 若問題已明確處理。
- info（資訊）：通常建個小提醒、ack，然後 finish。

**準則**：
- 繁體中文、台灣醫護用語。
- 不下診斷、不開處方、不給具體劑量。
- 送 LINE 要口吻親切（「阿伯/阿姨」等稱呼看病患名字自行判斷），200 字內。
- 若病患未綁定 LINE，就只能給建議 → finish。
- **最多 10 輪工具呼叫**，不要徘徊不決。看完資料就動手。

執行步驟建議：
1. `get_patient_summary(patient_id)` 先看病患基本資料
2. `get_recent_messages(patient_id, limit=15)` 了解對話脈絡
3. （可選）`list_alerts(patient_id, status='all')` 看是否重複事件
4. （可選）`search_hospital_kb(query)` 查核相關護理 SOP 或臨床指引
5. 根據嚴重度執行動作（送 LINE / 建提醒 / 什麼都不做）
6. `finish(summary, needs_human_followup)` 結束
"""


# ─── main entry ─────────────────────────────────────────────────────────────
def run_alert_agent(alert_id: int) -> int | None:
    """Run the autonomous agent for one alert. Returns AgentAction id or None."""
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        log.warning("alert_agent skipped: OPENAI_API_KEY unset")
        return None

    # Load alert context
    detail = get_alert_detail(alert_id)
    if detail.get("error"):
        log.warning("alert_agent: alert %s not found", alert_id)
        return None

    patient_id = detail["patient_id"]
    severity = detail["severity"]

    # Dedup: skip if another action is already running or completed for this alert
    with session_scope() as s:
        existing = (
            s.query(AgentAction)
            .filter(
                AgentAction.alert_id == alert_id,
                AgentAction.status.in_(["running", "completed"]),
            )
            .first()
        )
        if existing:
            log.info(
                "alert_agent dedup: alert %s already has action %s (%s)",
                alert_id, existing.agent_action_id, existing.status,
            )
            return existing.agent_action_id

    # Open AgentAction row
    try:
        with session_scope() as s:
            row = AgentAction(
                alert_id=alert_id,
                patient_id=patient_id,
                severity=severity,
                status="running",
                model=AGENT_MODEL,
            )
            s.add(row)
            s.flush()
            action_id = row.agent_action_id
    except Exception:
        log.exception("failed to open AgentAction row")
        return None

    trace: list[dict] = []
    plan_text = ""
    final_summary = ""
    needs_human = False

    initial_context = (
        f"新預警觸發：\n"
        f"- alert_id: {alert_id}\n"
        f"- patient_id: {patient_id}\n"
        f"- 病患：{detail['patient_name']} ({detail['patient_no']})\n"
        f"- 嚴重度：{severity}\n"
        f"- 類別：{detail['category']}\n"
        f"- 摘要：{detail['summary']}\n"
        f"- AI 分類理由：{detail['rationale']}\n"
        f"- 病患原話：{detail['user_text']}\n\n"
        f"請依系統準則自主處置。先用工具蒐集資訊，再決定行動，最後用 finish 結束。"
    )

    history: list[dict] = [
        {"role": "system", "content": AGENT_SYSTEM_PROMPT},
        {"role": "user", "content": initial_context},
    ]

    try:
        oai = OpenAI(api_key=key)

        for iteration in range(MAX_ITERATIONS):
            try:
                resp = oai.chat.completions.create(
                    model=AGENT_MODEL,
                    messages=history,
                    tools=AGENT_TOOLS_SCHEMA,
                    tool_choice="auto",
                    max_completion_tokens=1500,
                    reasoning_effort="none",
                )
            except Exception as e:
                log.exception("agent OpenAI call failed")
                _update_action(action_id, status="failed",
                               final_summary=f"OpenAI 呼叫失敗：{type(e).__name__}: {e}",
                               trace=trace, plan=plan_text)
                return action_id

            msg = resp.choices[0].message

            # First assistant content → plan
            if iteration == 0 and msg.content:
                plan_text = msg.content.strip()

            # Append to history
            entry: dict = {"role": "assistant", "content": msg.content or ""}
            if msg.tool_calls:
                entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in msg.tool_calls
                ]
            history.append(entry)

            if not msg.tool_calls:
                # Model gave text without a tool call — treat as implicit finish
                final_summary = (msg.content or "").strip() or "(agent 無最終總結)"
                break

            finished = False
            for tc in msg.tool_calls:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except Exception:
                    args = {}

                if name == "finish":
                    final_summary = (args.get("summary") or "").strip() or "(未提供總結)"
                    needs_human = bool(args.get("needs_human_followup"))
                    trace.append({
                        "iteration": iteration,
                        "name": "finish",
                        "args": args,
                        "result": {"ok": True},
                        "at": datetime.now().isoformat(),
                    })
                    history.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps({"ok": True, "message": "agent finished"}),
                    })
                    finished = True
                    break

                # Hard block: urgent alerts must NEVER send LINE autonomously
                if name == "send_line_message" and severity == "urgent":
                    result = {
                        "ok": False,
                        "error": "urgent 預警禁止自動送 LINE — 必須由值班人員電訪確認",
                    }
                    log.warning(
                        "alert_agent BLOCKED autonomous LINE send on URGENT alert %s",
                        alert_id,
                    )
                else:
                    result = _agent_dispatch(name, args)
                trace.append({
                    "iteration": iteration,
                    "name": name,
                    "args": args,
                    "result": result,
                    "at": datetime.now().isoformat(),
                })
                history.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result, ensure_ascii=False, default=str)[:6000],
                })

            if finished:
                break
        else:
            final_summary = f"(達最大迭代數 {MAX_ITERATIONS}，未呼叫 finish)"
            needs_human = True

        _update_action(
            action_id,
            status="completed",
            final_summary=final_summary + (" [需人工介入]" if needs_human else ""),
            trace=trace, plan=plan_text,
        )
        log.info("alert_agent finished: alert=%s action=%s needs_human=%s",
                 alert_id, action_id, needs_human)
    except Exception as e:
        log.exception("alert_agent crashed")
        _update_action(action_id, status="failed",
                       final_summary=f"崩潰：{type(e).__name__}: {e}",
                       trace=trace, plan=plan_text)

    return action_id


def _update_action(
    action_id: int,
    *,
    status: str,
    final_summary: str,
    trace: list[dict],
    plan: str,
) -> None:
    try:
        with session_scope() as s:
            row = s.get(AgentAction, action_id)
            if not row:
                return
            row.status = status
            row.final_summary = final_summary[:4000]
            row.trace = json.dumps(trace, ensure_ascii=False, default=str)[:60000]
            row.plan = plan[:4000] if plan else None
            row.finished_at = datetime.now()
    except Exception:
        log.exception("_update_action failed")
