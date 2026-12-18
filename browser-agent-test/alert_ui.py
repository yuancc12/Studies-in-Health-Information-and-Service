"""Streamlit 預警通知頁面 — 系統人員看 AI 判定的高風險對話。

列出 Alert 表的 `new` 紀錄（可過濾），提供 Ack / Dismiss 動作。
每張卡片提供「🤖 AI 建議」摺疊區：AI 讀病患歷史 + 預警內容後建議處置。
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from html import escape

import streamlit as st
from openai import OpenAI

from agent_tools import (
    confirm_line_push,
    get_patient_summary,
    get_recent_messages,
    propose_line_push,
)
from db import Alert, Patient, audit, session_scope


ASSIST_MODEL = (
    os.getenv("STAFF_AGENT_MODEL", "").strip()
    or "gpt-6-luna"
)

ALERT_ASSIST_PROMPT = """你是護理師的照護助手。閱讀下列預警 + 病患近期狀況，給出 2-3 句具體建議。

輸出 JSON（不要 markdown fence）：
{
  "risk_assessment": "一兩句話評估這筆預警的實際風險（會不會真的有事）",
  "recommended_actions": ["具體行動 1（例如：15 分鐘內電訪確認意識）", "行動 2", ...],
  "line_draft": "如果適合用 LINE 聯絡病患，給一則 100-200 字的繁中草稿；若不適合（例如 urgent 應電訪），填 null"
}

準則：繁中、台灣醫護用語、具體可執行、不下診斷、urgent 等級優先建議真人介入。"""


ALERT_CSS = """
<style>
.alert-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-left: 6px solid var(--sev, #94a3b8);
    border-radius: 12px;
    padding: 14px 18px;
    margin-bottom: 12px;
    box-shadow: 0 2px 6px rgba(0,0,0,.04);
}
.alert-card.urgent  { --sev: #dc2626; background: linear-gradient(90deg, #fef2f2 0%, #ffffff 40%); }
.alert-card.warning { --sev: #d97706; background: linear-gradient(90deg, #fffbeb 0%, #ffffff 40%); }
.alert-card.info    { --sev: #2563eb; }

.alert-head {
    display: flex; align-items: center; gap: 10px;
    margin-bottom: 8px;
}
.alert-sev-pill {
    font-size: 11px; font-weight: 800; letter-spacing: .05em;
    padding: 3px 10px; border-radius: 999px;
    color: #fff;
}
.alert-sev-pill.urgent  { background: #dc2626; }
.alert-sev-pill.warning { background: #d97706; }
.alert-sev-pill.info    { background: #2563eb; }
.alert-cat-pill {
    font-size: 11px; font-weight: 600;
    padding: 3px 10px; border-radius: 999px;
    background: #f1f5f9; color: #475569;
}
.alert-patient {
    font-weight: 700; font-size: 14px; color: #0f172a;
}
.alert-ts {
    margin-left: auto;
    font-size: 11px; color: #94a3b8;
}

.alert-summary {
    font-size: 15px; font-weight: 600; color: #0f172a;
    margin-bottom: 6px; line-height: 1.5;
}
.alert-rationale {
    font-size: 13px; color: #475569;
    line-height: 1.55;
    padding: 8px 12px;
    background: #f8fafc;
    border-radius: 8px;
    margin-bottom: 6px;
}
.alert-usertext {
    font-size: 13px; color: #334155;
    line-height: 1.55;
    padding: 8px 12px;
    background: #eff6ff;
    border-radius: 8px;
    border-left: 3px solid #60a5fa;
    margin-bottom: 8px;
    font-style: italic;
}
.alert-usertext .lbl {
    font-size: 10px; font-weight: 700; color: #1e40af;
    display: block; margin-bottom: 3px;
    font-style: normal; letter-spacing: .05em;
}

.alert-metric {
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
    border: 1px solid rgba(255,255,255,.08);
    border-radius: 12px;
    padding: 16px 20px;
    color: #fff;
}
.alert-metric .v { font-size: 30px; font-weight: 700; }
.alert-metric .l { font-size: 11px; color: #94a3b8; text-transform: uppercase; letter-spacing: .08em; margin-top: 2px; }
.alert-metric.urgent .v  { color: #fca5a5; }
.alert-metric.warning .v { color: #fcd34d; }

.alert-empty {
    text-align: center;
    padding: 4rem 2rem;
    color: #94a3b8;
    background: #f8fafc;
    border: 1px dashed #cbd5e1;
    border-radius: 14px;
}
.alert-empty .ico { font-size: 3.5rem; margin-bottom: .8rem; }

/* ── AI assist panel on each alert card ──────────────── */
.ai-assist-box {
    background: linear-gradient(135deg, #f8fafc 0%, #eff6ff 100%);
    border: 1px solid #c7d2fe;
    border-radius: 10px;
    padding: 12px 14px;
    margin-top: 8px;
}
.ai-assist-box .label {
    font-size: 11px; font-weight: 800; color: #4338ca;
    letter-spacing: .05em; margin-bottom: 6px;
    display: block;
}
.ai-assist-box .risk {
    font-size: 13px; color: #312e81; line-height: 1.55;
    margin-bottom: 8px;
}
.ai-assist-box .actions {
    margin: 4px 0 8px 0; padding-left: 20px;
    font-size: 13px; color: #1e3a8a;
}
.ai-assist-box .actions li { margin-bottom: 3px; line-height: 1.5; }
.ai-assist-box .draft {
    background: #fff;
    border: 1px dashed #818cf8;
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 13px; line-height: 1.55;
    color: #1e1b4b;
    margin-top: 6px;
    white-space: pre-wrap;
}
.ai-assist-box .draft-label {
    font-size: 10px; font-weight: 700; color: #4338ca;
    letter-spacing: .05em; margin-bottom: 4px;
}
</style>
"""

SEV_LABEL = {"urgent": "🚨 緊急", "warning": "⚠️ 注意", "info": "ℹ️ 資訊"}
CAT_LABEL = {
    "emergency_symptom": "急症徵兆",
    "mental_health": "心理健康",
    "medication_concern": "用藥疑慮",
    "chronic_worsening": "慢性病惡化",
    "fall_injury": "跌倒傷害",
    "other": "其他",
}


def count_new_alerts() -> int:
    """Sidebar badge helper. Returns 0 on any DB error (badge just won't show)."""
    try:
        with session_scope() as s:
            return s.query(Alert).filter(Alert.status == "new").count()
    except Exception:
        return 0


def _fmt_ts(ts: datetime | None) -> str:
    return ts.strftime("%Y-%m-%d %H:%M") if ts else "-"


def _ai_assist(
    alert_id: int,
    patient_name: str,
    severity: str,
    summary: str,
    rationale: str,
    user_text: str,
) -> dict:
    """Pull the patient's recent context then ask AI for a handling recommendation."""
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return {"error": "OPENAI_API_KEY 未設定"}

    try:
        # Look up patient_id via alert
        with session_scope() as s:
            al = s.get(Alert, alert_id)
            if not al:
                return {"error": "alert not found"}
            patient_id = al.patient_id

        summary_data = get_patient_summary(patient_id)
        recent = get_recent_messages(patient_id, limit=10)

        context_parts = [
            f"病患：{patient_name}",
            f"病患摘要：{json.dumps(summary_data, ensure_ascii=False, default=str)}",
            f"預警嚴重度：{severity}",
            f"預警摘要：{summary}",
            f"AI 判定理由：{rationale}",
            f"病患原話：{user_text}",
            "",
            "近期對話（含本次）：",
        ]
        for m in recent:
            context_parts.append(f"  [{m['role']}] {m['content'][:200]}")

        oai = OpenAI(api_key=key)
        resp = oai.chat.completions.create(
            model=ASSIST_MODEL,
            messages=[
                {"role": "system", "content": ALERT_ASSIST_PROMPT},
                {"role": "user", "content": "\n".join(context_parts)},
            ],
            response_format={"type": "json_object"},
            max_completion_tokens=800,
        )
        raw = resp.choices[0].message.content or "{}"
        data = json.loads(raw)
        data["_patient_id"] = patient_id
        return data
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def _render_ai_assist(a: dict, ai: dict) -> None:
    if "error" in ai:
        st.error(f"AI 建議失敗：{ai['error']}")
        return

    actions = ai.get("recommended_actions") or []
    actions_html = "".join(f"<li>{escape(x)}</li>" for x in actions if x)
    risk = escape(ai.get("risk_assessment") or "(AI 未提供評估)")
    draft = ai.get("line_draft")

    draft_block = ""
    if draft:
        draft_block = (
            f'<div class="draft-label">💬 建議 LINE 訊息草稿</div>'
            f'<div class="draft">{escape(draft)}</div>'
        )

    st.markdown(
        f'<div class="ai-assist-box">'
        f'<span class="label">🤖 AI 建議</span>'
        f'<div class="risk"><b>風險評估：</b>{risk}</div>'
        + (f'<ul class="actions">{actions_html}</ul>' if actions_html else "")
        + draft_block
        + "</div>",
        unsafe_allow_html=True,
    )

    # If AI drafted a LINE message, offer a send button that uses propose + confirm.
    if draft and ai.get("_patient_id"):
        if st.button("📨 送出此 LINE 草稿", key=f"send_ai_{a['alert_id']}", width="stretch"):
            prop_result = propose_line_push(
                patient_id=ai["_patient_id"],
                text=draft,
                reason=f"AI 針對預警 #{a['alert_id']} 草擬",
            )
            if not prop_result.get("ok"):
                st.error(f"送出失敗：{prop_result.get('error')}")
            else:
                confirm = confirm_line_push(
                    prop_result["proposal"], actor=f"alert_ui_alert_{a['alert_id']}",
                )
                if confirm.get("ok"):
                    st.success(f"已送出給 {a['patient_name']}")
                else:
                    st.error(f"送出失敗：{confirm.get('error')}")


def _render_card(a: dict) -> None:
    sev = a["severity"]
    sev_label = SEV_LABEL.get(sev, sev)
    cat_label = CAT_LABEL.get(a["category"] or "other", a["category"] or "")

    user_text_block = ""
    if a["user_text"]:
        user_text_block = (
            f'<div class="alert-usertext">'
            f'<span class="lbl">病患原話</span>'
            f'{escape(a["user_text"])}'
            f'</div>'
        )

    rationale_block = ""
    if a["rationale"]:
        rationale_block = (
            f'<div class="alert-rationale">{escape(a["rationale"])}</div>'
        )

    st.markdown(
        f'<div class="alert-card {sev}">'
        f'  <div class="alert-head">'
        f'    <span class="alert-sev-pill {sev}">{sev_label}</span>'
        f'    <span class="alert-cat-pill">{escape(cat_label)}</span>'
        f'    <span class="alert-patient">{escape(a["patient_name"])} · {escape(a["patient_no"])}</span>'
        f'    <span class="alert-ts">{_fmt_ts(a["created_at"])}</span>'
        f'  </div>'
        f'  <div class="alert-summary">{escape(a["summary"])}</div>'
        f'  {rationale_block}'
        f'  {user_text_block}'
        f'</div>',
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns([1, 1, 1, 3])
    with c1:
        if st.button("✅ 確認處理", key=f"ack_{a['alert_id']}", width="stretch"):
            _update_alert_status(a["alert_id"], "acked")
            st.rerun()
    with c2:
        if st.button("🗑️ 忽略", key=f"dis_{a['alert_id']}", width="stretch"):
            _update_alert_status(a["alert_id"], "dismissed")
            st.rerun()
    with c3:
        ai_key = f"ai_{a['alert_id']}"
        if st.button("🤖 AI 建議", key=f"gen_{a['alert_id']}", width="stretch"):
            with st.spinner("AI 讀取病患紀錄中…"):
                st.session_state[ai_key] = _ai_assist(
                    a["alert_id"], a["patient_name"], a["severity"],
                    a["summary"], a["rationale"] or "", a["user_text"] or "",
                )
            st.rerun()

    # If assist has been generated for this alert, render it.
    ai = st.session_state.get(f"ai_{a['alert_id']}")
    if ai:
        _render_ai_assist(a, ai)


def _update_alert_status(alert_id: int, new_status: str) -> None:
    try:
        with session_scope() as s:
            a = s.get(Alert, alert_id)
            if not a:
                return
            a.status = new_status
            a.acked_by = "ui"
            a.acked_at = datetime.now()
        audit(f"alert_{new_status}", payload=f"alert_id={alert_id}", actor="ui")
    except Exception as e:
        st.error(f"更新失敗：{type(e).__name__}: {e}")


def _fetch_alerts(status_filter: str, sev_filter: str) -> list[dict]:
    with session_scope() as s:
        q = s.query(Alert, Patient).join(Patient, Alert.patient_id == Patient.patient_id)
        if status_filter != "全部":
            q = q.filter(Alert.status == status_filter)
        if sev_filter != "全部":
            q = q.filter(Alert.severity == sev_filter)
        q = q.order_by(Alert.created_at.desc())
        return [
            {
                "alert_id": a.alert_id,
                "severity": a.severity,
                "category": a.category,
                "summary": a.summary,
                "rationale": a.rationale,
                "user_text": a.user_text,
                "status": a.status,
                "created_at": a.created_at,
                "patient_name": p.name,
                "patient_no": p.patient_no,
            }
            for a, p in q.all()
        ]


def _fetch_counts() -> dict:
    with session_scope() as s:
        new_urgent = s.query(Alert).filter(Alert.status == "new", Alert.severity == "urgent").count()
        new_warn = s.query(Alert).filter(Alert.status == "new", Alert.severity == "warning").count()
        new_info = s.query(Alert).filter(Alert.status == "new", Alert.severity == "info").count()
        total = s.query(Alert).count()
    return {"urgent": new_urgent, "warning": new_warn, "info": new_info, "total": total}


def render_alert_page() -> None:
    """Entry point from app.py."""
    st.markdown(ALERT_CSS, unsafe_allow_html=True)
    st.markdown("## 🚨 預警通知")
    st.caption("AI 自動判定的高風險對話。緊急與注意等級需要照護人員儘快處理。")

    try:
        counts = _fetch_counts()
    except Exception as e:
        st.error(
            f"❌ 讀取 Alert 失敗：{type(e).__name__}: {e}\n\n"
            "若訊息是「Invalid object name 'Alert'」，請重啟 webhook.py — "
            "它會自動建表。"
        )
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(
            f'<div class="alert-metric urgent"><div class="v">{counts["urgent"]}</div>'
            f'<div class="l">待處理 · 緊急</div></div>',
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f'<div class="alert-metric warning"><div class="v">{counts["warning"]}</div>'
            f'<div class="l">待處理 · 注意</div></div>',
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f'<div class="alert-metric"><div class="v">{counts["info"]}</div>'
            f'<div class="l">待處理 · 資訊</div></div>',
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            f'<div class="alert-metric"><div class="v">{counts["total"]}</div>'
            f'<div class="l">總紀錄</div></div>',
            unsafe_allow_html=True,
        )

    st.markdown("---")

    f1, f2, f3 = st.columns([1, 1, 3])
    with f1:
        status_filter = st.selectbox(
            "狀態", ["new", "全部", "acked", "dismissed"],
            format_func=lambda s: {
                "new": "🔴 待處理", "全部": "全部",
                "acked": "✅ 已處理", "dismissed": "🗑️ 已忽略",
            }[s],
            index=0,
        )
    with f2:
        sev_filter = st.selectbox(
            "嚴重度", ["全部", "urgent", "warning", "info"],
            format_func=lambda s: {
                "全部": "全部", "urgent": "🚨 緊急",
                "warning": "⚠️ 注意", "info": "ℹ️ 資訊",
            }[s],
            index=0,
        )
    with f3:
        st.markdown("<div style='padding-top: 1.75rem'></div>", unsafe_allow_html=True)
        if st.button("🔄 重新整理", key="alert_refresh"):
            st.rerun()

    try:
        alerts = _fetch_alerts(status_filter, sev_filter)
    except Exception as e:
        st.error(f"❌ 查詢失敗：{type(e).__name__}: {e}")
        return

    if not alerts:
        st.markdown(
            '<div class="alert-empty">'
            '<div class="ico">🌤️</div>'
            '目前沒有符合條件的預警。'
            '</div>',
            unsafe_allow_html=True,
        )
        return

    st.markdown(f"**{len(alerts)} 筆紀錄**")
    for a in alerts:
        _render_card(a)
