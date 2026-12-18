"""Streamlit 聊天記錄頁面。

左欄：已綁定病患清單（含最後訊息時間 / 筆數）
右欄：選中病患的完整 LINE 對話紀錄（使用者 vs AI 氣泡）
"""
from __future__ import annotations

from datetime import datetime
from html import escape

import streamlit as st
from sqlalchemy import case, func

from db import Conversation, LineBinding, Message, Patient, session_scope


CHAT_CSS = """
<style>
.chat-container {
    max-height: 620px;
    overflow-y: auto;
    padding: 1.1rem 1rem;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    box-shadow: inset 0 1px 3px rgba(0,0,0,.04);
}
.msg-row { display: flex; margin-bottom: 12px; }
.msg-row.user { justify-content: flex-end; }
.msg-row.assistant { justify-content: flex-start; }
.msg-row.system { justify-content: center; }
.msg-col { max-width: 72%; display: flex; flex-direction: column; }
.msg-row.user .msg-col { align-items: flex-end; }

.msg-bubble {
    padding: 10px 14px;
    border-radius: 14px;
    font-size: 14px;
    line-height: 1.6;
    word-wrap: break-word;
    box-shadow: 0 1px 2px rgba(0,0,0,.05);
}
.msg-bubble.user {
    background: linear-gradient(135deg, #2563eb 0%, #1e40af 100%);
    color: #fff;
    border-bottom-right-radius: 4px;
}
.msg-bubble.assistant {
    background: #f1f5f9;
    color: #0f172a;
    border-bottom-left-radius: 4px;
}
.msg-bubble.system {
    background: #fef3c7;
    color: #78350f;
    font-size: 12px;
    font-style: italic;
}

.msg-meta {
    font-size: 11px;
    color: #94a3b8;
    margin-top: 3px;
    padding: 0 4px;
}

.chat-header-card {
    background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%);
    color: #fff;
    border-radius: 14px;
    padding: 14px 20px;
    margin-bottom: 14px;
    display: flex;
    justify-content: space-between;
    align-items: center;
}
.chat-header-card .title { font-size: 1.1rem; font-weight: 700; }
.chat-header-card .meta  { font-size: .78rem; opacity: .85; margin-top: 2px; }
.chat-header-card .badge {
    background: rgba(255,255,255,.18);
    border: 1px solid rgba(255,255,255,.3);
    border-radius: 999px;
    padding: .25rem .8rem;
    font-size: .75rem;
    font-weight: 600;
}

.empty-state {
    text-align: center;
    padding: 4rem 2rem;
    color: #94a3b8;
    background: #f8fafc;
    border: 1px dashed #cbd5e1;
    border-radius: 14px;
}
.empty-state .ico { font-size: 3rem; margin-bottom: .8rem; }
.empty-state .ttl { font-size: 1rem; font-weight: 600; color: #475569; margin-bottom: .3rem; }

.patient-tile-label {
    font-size: 11px; color: #94a3b8;
    margin: -8px 0 6px 2px;
}
</style>
"""


def _fmt_ts(ts: datetime | None) -> str:
    return ts.strftime("%Y-%m-%d %H:%M") if ts else "-"


def _relative_ts(ts: datetime | None) -> str:
    if not ts:
        return "尚無對話"
    delta = datetime.now() - ts
    s = delta.total_seconds()
    if s < 60:
        return f"{int(s)} 秒前"
    if s < 3600:
        return f"{int(s // 60)} 分鐘前"
    if s < 86400:
        return f"{int(s // 3600)} 小時前"
    if s < 7 * 86400:
        return f"{int(s // 86400)} 天前"
    return ts.strftime("%Y-%m-%d")


def _fetch_bound_patients() -> list[dict]:
    """Return list of bound patients with message stats, sorted by latest activity."""
    with session_scope() as s:
        msg_stats = (
            s.query(
                Conversation.patient_id.label("pid"),
                func.count(Message.message_id).label("cnt"),
                func.max(Message.created_at).label("last_ts"),
            )
            .join(Message, Message.conversation_id == Conversation.conversation_id)
            .group_by(Conversation.patient_id)
            .subquery()
        )
        # SQL Server doesn't support NULLS LAST → emulate with CASE WHEN
        null_last = case((msg_stats.c.last_ts.is_(None), 1), else_=0)
        rows = (
            s.query(Patient, LineBinding, msg_stats.c.cnt, msg_stats.c.last_ts)
            .join(LineBinding, LineBinding.patient_id == Patient.patient_id)
            .outerjoin(msg_stats, msg_stats.c.pid == Patient.patient_id)
            .order_by(null_last, msg_stats.c.last_ts.desc(), Patient.patient_id)
            .all()
        )
        return [
            {
                "patient_id": p.patient_id,
                "patient_no": p.patient_no,
                "name": p.name,
                "bound_at": b.bound_at,
                "line_display_name": b.display_name or "",
                "msg_count": int(cnt or 0),
                "last_ts": last_ts,
            }
            for p, b, cnt, last_ts in rows
        ]


def _fetch_messages(patient_id: int) -> list[dict]:
    with session_scope() as s:
        msgs = (
            s.query(Message)
            .join(Conversation, Conversation.conversation_id == Message.conversation_id)
            .filter(Conversation.patient_id == patient_id)
            .order_by(Message.created_at, Message.message_id)
            .all()
        )
        return [
            {
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at,
                "model": m.model,
            }
            for m in msgs
        ]


def _render_bubbles(messages: list[dict]) -> str:
    html = ['<div class="chat-container">']
    for m in messages:
        role = m["role"] if m["role"] in ("user", "assistant", "system") else "system"
        content = escape(m["content"]).replace("\n", "<br>")
        meta_bits = [_fmt_ts(m["created_at"])]
        if m.get("model") and role == "assistant":
            meta_bits.append(m["model"])
        meta = " · ".join(meta_bits)
        html.append(
            f'<div class="msg-row {role}">'
            f'  <div class="msg-col">'
            f'    <div class="msg-bubble {role}">{content}</div>'
            f'    <div class="msg-meta">{meta}</div>'
            f'  </div>'
            f'</div>'
        )
    html.append("</div>")
    return "\n".join(html)


def render_chat_page() -> None:
    """Entry point from app.py."""
    st.markdown(CHAT_CSS, unsafe_allow_html=True)
    st.markdown("## 💬 聊天記錄")
    st.caption("查看已綁定病患在 LINE 上與 AI 的完整對話。")

    try:
        patients = _fetch_bound_patients()
    except Exception as e:
        st.error(f"❌ 資料庫錯誤：{type(e).__name__}: {e}")
        return

    if not patients:
        st.info("還沒有已綁定的病患。到「👤 病患管理」確認 LINE 綁定狀態。")
        return

    if "chat_selected_pid" not in st.session_state:
        st.session_state.chat_selected_pid = patients[0]["patient_id"]

    col_left, col_right = st.columns([1, 2])

    # ── Left: patient list ────────────────────────────────────────
    with col_left:
        st.markdown("### 綁定病患")
        for pd in patients:
            selected = pd["patient_id"] == st.session_state.chat_selected_pid
            prefix = "▸ " if selected else "  "
            btn_label = f"{prefix}{pd['name']} · {pd['patient_no']}"
            if st.button(btn_label, key=f"chat_pick_{pd['patient_id']}", width="stretch"):
                st.session_state.chat_selected_pid = pd["patient_id"]
                st.rerun()
            count_bits = (
                f"💬 {pd['msg_count']} 則 · {_relative_ts(pd['last_ts'])}"
                if pd["msg_count"]
                else "尚無對話"
            )
            st.markdown(
                f'<div class="patient-tile-label">{count_bits}</div>',
                unsafe_allow_html=True,
            )

        st.markdown("---")
        if st.button("🔄 重新載入", key="chat_refresh", width="stretch"):
            st.rerun()

    # ── Right: conversation thread ────────────────────────────────
    with col_right:
        sel_pid = st.session_state.chat_selected_pid
        sel = next((x for x in patients if x["patient_id"] == sel_pid), None)
        if not sel:
            st.info("選一位病患查看對話。")
            return

        display_name = f"（LINE：{sel['line_display_name']}）" if sel["line_display_name"] else ""
        st.markdown(
            f'<div class="chat-header-card">'
            f'  <div>'
            f'    <div class="title">{escape(sel["name"])} · {escape(sel["patient_no"])}</div>'
            f'    <div class="meta">綁定於 {_fmt_ts(sel["bound_at"])} {escape(display_name)}</div>'
            f'  </div>'
            f'  <div class="badge">💬 {sel["msg_count"]} 則</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        if sel["msg_count"] == 0:
            st.markdown(
                '<div class="empty-state">'
                '<div class="ico">💭</div>'
                '<div class="ttl">還沒有對話</div>'
                '請此病患在 LINE 跟 bot 聊聊，記錄會自動出現在這裡。'
                '</div>',
                unsafe_allow_html=True,
            )
            return

        try:
            messages = _fetch_messages(sel_pid)
        except Exception as e:
            st.error(f"讀取訊息失敗：{type(e).__name__}: {e}")
            return

        st.markdown(_render_bubbles(messages), unsafe_allow_html=True)
