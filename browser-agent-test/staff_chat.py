"""值班人員 AI Agent 聊天室。

值班人員（護理師、健康管理師）在這裡用自然語言跟 AI 對話，AI 可以：
- 查病患資料、對話紀錄、預警
- 直接 ack alert、建提醒
- **草擬** LINE 訊息給病患（需值班按鈕確認才會真的送）

Agent loop 用 OpenAI function calling。工具都在 agent_tools.py。
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from html import escape

import streamlit as st
from openai import OpenAI

from agent_tools import TOOLS_SCHEMA, confirm_line_push, dispatch


STAFF_AGENT_MODEL = (
    os.getenv("STAFF_AGENT_MODEL", "").strip()
    or "gpt-6-luna"
)

STAFF_SYSTEM_PROMPT = """你是 HealthAgent 系統中「值班人員」的 AI 助手，協助護理師/健康管理師處理病患照護事務。

你的職責：
1. **主動查資料**：當值班人員詢問病患狀況時，先用 tools 查病患摘要、最近訊息、未處理預警，再回答。
2. **協助判讀預警**：遇到 urgent/warning alert 時，說明風險、建議下一步、必要時幫忙 ack。
3. **直接送出 LINE 訊息**：當值班要聯絡病患，直接用 `send_line_message` 送出 — 訊息立即傳達，不需值班手動確認。
4. **幫忙建提醒**：病患需要後續追蹤時，用 `create_reminder` 建立。
5. **設定自我提醒**：值班人員說「提醒我 HH:MM 做某事」、「X點X分提醒我」時，**立刻呼叫 `create_self_reminder`**，不要說做不到或叫對方自己設鬧鐘。提醒會在指定時間透過 LINE 推播給值班人員本人。

來源引用準則：
- 當你使用知識庫（`search_hospital_kb`）或病患文件（`search_patient_docs`）的查詢結果時，**必須**在引用的句尾標注來源，格式為【來源：檔案名稱，章節名稱】。例如：【來源：hypertension_protocol.md，血壓控制目標】。
- 若同一段落引用多個來源，全部列出，例如：【來源：diet_guide.md，低鹽飲食；medication_sop.md，服藥時間】。
- `source` 欄位為檔案名稱，`section` 欄位為章節標題，兩者都要引用。若 `section` 為空，則只標注檔案名稱。
- 若資訊來自病患資料庫查詢（非知識庫文件），則不需要標注【來源】。

溝通準則：
- 一律使用繁體中文，台灣醫護用語。
- 回答要**簡潔**、條列、重點優先。值班很忙。
- 遇到 urgent 等級的預警，優先建議「立刻電訪確認」或「通知值班醫師」等真人介入，不要只靠 LINE 回覆。
- 你不是醫師，不下診斷、不開處方、不給具體劑量建議。遇到臨床決策問題，建議值班諮詢醫師。
- 現在時間：{now}
"""

# ── Agent loop ──────────────────────────────────────────────────────────────
MAX_TOOL_ITERATIONS = 8   # safety cap — AI can call up to 8 rounds of tools


def _get_client() -> OpenAI | None:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    return OpenAI(api_key=key)


def _run_agent_turn(
    user_msg: str,
    history: list[dict],
) -> tuple[str, list[dict], list[dict]]:
    """Run one agent turn: send user msg, loop through tool calls, return final text.

    Returns (final_text, updated_history, tool_trace).
      - updated_history: the full OpenAI messages array (system + all turns incl. tool calls)
      - tool_trace: display-friendly list of {name, args, result_preview} per tool call
    """
    oai = _get_client()
    if not oai:
        return "⚠️ OPENAI_API_KEY 未設定。", history, []

    # Prepend system if history is empty
    if not history or history[0].get("role") != "system":
        history = [{
            "role": "system",
            "content": STAFF_SYSTEM_PROMPT.format(now=datetime.now().strftime("%Y-%m-%d %H:%M")),
        }] + history

    history.append({"role": "user", "content": user_msg})
    tool_trace: list[dict] = []

    for _ in range(MAX_TOOL_ITERATIONS):
        try:
            resp = oai.chat.completions.create(
                model=STAFF_AGENT_MODEL,
                messages=history,
                tools=TOOLS_SCHEMA,
                tool_choice="auto",
                max_completion_tokens=2000,
                reasoning_effort="none",  # reasoning models require this to allow function tools
            )
        except Exception as e:
            err = f"⚠️ AI 呼叫失敗：{type(e).__name__}: {e}"
            return err, history, tool_trace

        msg = resp.choices[0].message

        # Append the assistant message (may contain tool_calls)
        asst_entry: dict = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            asst_entry["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ]
        history.append(asst_entry)

        # No tool calls → done
        if not msg.tool_calls:
            return (msg.content or "").strip() or "(AI 無回應)", history, tool_trace

        # Execute each tool call
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except Exception:
                args = {}
            result = dispatch(name, args)

            # If propose_line_push succeeded, stash proposal into session for UI
            if name == "propose_line_push" and isinstance(result, dict):
                prop = result.get("proposal")
                if prop:
                    st.session_state.setdefault("pending_pushes", []).append(prop)

            # Compact preview for display
            result_preview = result
            if isinstance(result, list) and len(result) > 5:
                result_preview = result[:5] + [f"... 共 {len(result)} 筆"]
            tool_trace.append({
                "name": name,
                "args": args,
                "result": result_preview,
            })

            history.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, ensure_ascii=False, default=str)[:8000],
            })

    # Hit iteration cap — ask model one more time without tools to force a text answer
    try:
        resp = oai.chat.completions.create(
            model=STAFF_AGENT_MODEL,
            messages=history + [{
                "role": "user",
                "content": "（系統：已達工具呼叫上限，請用目前已有的資訊給出最終回答）",
            }],
            max_completion_tokens=1500,
            reasoning_effort="none",
        )
        final = (resp.choices[0].message.content or "").strip() or "(已達工具上限，AI 無回應)"
    except Exception as e:
        final = f"⚠️ 已達工具上限且後續呼叫失敗：{type(e).__name__}: {e}"
    history.append({"role": "assistant", "content": final})
    return final, history, tool_trace


# ── CSS + UI ────────────────────────────────────────────────────────────────
STAFF_CHAT_CSS = """
<style>
.staff-hero {
    background: linear-gradient(135deg, #0f172a 0%, #1e40af 70%, #d97706 120%);
    color: #fff;
    border-radius: 16px;
    padding: 18px 24px;
    margin-bottom: 16px;
}
.staff-hero h2 { margin: 0 0 4px; font-weight: 700; }
.staff-hero p  { margin: 0; opacity: .85; font-size: .9rem; }

.staff-msg-user, .staff-msg-asst {
    border-radius: 12px;
    padding: 10px 14px;
    margin-bottom: 8px;
    line-height: 1.6;
    font-size: 14px;
}
.staff-msg-user {
    background: linear-gradient(135deg, #1e40af 0%, #2563eb 100%);
    color: #fff;
    margin-left: 20%;
}
.staff-msg-asst {
    background: #f1f5f9;
    color: #0f172a;
    margin-right: 20%;
}
.staff-tool {
    background: #fef3c7;
    border-left: 4px solid #d97706;
    border-radius: 8px;
    padding: 8px 12px;
    margin: 6px 20% 6px 0;
    font-size: 12px;
    color: #78350f;
    font-family: 'Consolas', monospace;
}
.staff-tool .tname { font-weight: 700; color: #92400e; }
.staff-tool pre {
    margin: 4px 0 0; white-space: pre-wrap; word-break: break-word;
    font-size: 11px; color: #78350f;
}

.push-draft {
    background: #fff7ed;
    border: 2px solid #fb923c;
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 10px;
}
.push-draft .head {
    font-weight: 700; color: #9a3412;
    margin-bottom: 6px; font-size: 13px;
}
.push-draft .meta {
    font-size: 11px; color: #c2410c; margin-bottom: 8px;
}
.push-draft .text {
    background: #fff;
    border: 1px dashed #fdba74;
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 13px; line-height: 1.6;
    color: #431407; white-space: pre-wrap;
}
.push-draft .reason {
    font-size: 11px; color: #78350f;
    margin-top: 6px; font-style: italic;
}
</style>
"""


def _render_tool_trace(trace: list[dict]) -> None:
    for t in trace:
        args_s = json.dumps(t["args"], ensure_ascii=False, default=str)[:300]
        res_s = json.dumps(t["result"], ensure_ascii=False, default=str, indent=2)[:600]
        st.markdown(
            f'<div class="staff-tool">'
            f'<span class="tname">🔧 {escape(t["name"])}</span>({escape(args_s)})'
            f'<pre>{escape(res_s)}</pre>'
            f'</div>',
            unsafe_allow_html=True,
        )


def _render_pending_pushes() -> None:
    """Show pending LINE push drafts with confirm/cancel buttons."""
    pushes = st.session_state.get("pending_pushes", [])
    if not pushes:
        return

    st.markdown("### 📤 待確認：LINE 訊息草稿")
    for prop in list(pushes):  # copy — we may mutate
        pid = prop["proposal_id"]
        st.markdown(
            f'<div class="push-draft">'
            f'<div class="head">📨 傳給 {escape(prop["patient_name"])} · {escape(prop["patient_no"])}</div>'
            f'<div class="meta">草擬時間 {escape(prop["created_at"][:19])}</div>'
            f'<div class="text">{escape(prop["text"])}</div>'
            + (f'<div class="reason">💡 AI 理由：{escape(prop["reason"])}</div>' if prop.get("reason") else "")
            + f'</div>',
            unsafe_allow_html=True,
        )
        c1, c2, c3 = st.columns([1, 1, 4])
        with c1:
            if st.button("✅ 確認送出", key=f"send_{pid}", width="stretch"):
                result = confirm_line_push(prop, actor="staff_chat")
                if result.get("ok"):
                    st.success(f"已送出給 {prop['patient_name']}")
                else:
                    st.error(f"送出失敗：{result.get('error')}")
                st.session_state["pending_pushes"] = [
                    x for x in st.session_state["pending_pushes"] if x["proposal_id"] != pid
                ]
                st.rerun()
        with c2:
            if st.button("🗑️ 取消", key=f"cancel_{pid}", width="stretch"):
                st.session_state["pending_pushes"] = [
                    x for x in st.session_state["pending_pushes"] if x["proposal_id"] != pid
                ]
                st.rerun()


def render_staff_chat_page() -> None:
    st.markdown(STAFF_CHAT_CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="staff-hero">'
        '<h2>🤖 值班 AI 助手</h2>'
        '<p>問病患狀況、查預警、建提醒、擬訊息給病患。訊息送出需要你按確認。</p>'
        '</div>',
        unsafe_allow_html=True,
    )

    # State
    if "staff_chat_history" not in st.session_state:
        st.session_state.staff_chat_history = []  # OpenAI format
    if "staff_chat_display" not in st.session_state:
        st.session_state.staff_chat_display = []  # {role, content, tool_trace?}
    if "pending_pushes" not in st.session_state:
        st.session_state.pending_pushes = []

    # Top controls
    c1, c2 = st.columns([5, 1])
    with c1:
        st.caption(f"模型：`{STAFF_AGENT_MODEL}` · 可用工具：{len(TOOLS_SCHEMA)} 個")
    with c2:
        if st.button("🧹 清空對話", key="staff_clear", width="stretch"):
            st.session_state.staff_chat_history = []
            st.session_state.staff_chat_display = []
            st.rerun()

    _render_pending_pushes()

    st.markdown("---")

    # Chat history
    for turn in st.session_state.staff_chat_display:
        role = turn["role"]
        content = turn["content"]
        if role == "user":
            st.markdown(
                f'<div class="staff-msg-user">{escape(content).replace(chr(10), "<br>")}</div>',
                unsafe_allow_html=True,
            )
        else:
            if turn.get("tool_trace"):
                _render_tool_trace(turn["tool_trace"])
            st.markdown(
                f'<div class="staff-msg-asst">{escape(content).replace(chr(10), "<br>")}</div>',
                unsafe_allow_html=True,
            )

    # Input
    st.markdown("---")
    with st.form(key="staff_chat_form", clear_on_submit=True):
        user_input = st.text_area(
            "問 AI 助手",
            placeholder="例如：\n・李太太最近幾天狀況如何？\n・有哪些待處理的 urgent 預警\n・幫我草擬一則訊息給王先生問他今天用藥狀況",
            height=90,
            label_visibility="collapsed",
        )
        submit = st.form_submit_button("📤 送出", width="stretch")

    if submit and user_input.strip():
        with st.spinner("AI 助手思考中…"):
            final_text, new_history, tool_trace = _run_agent_turn(
                user_input.strip(),
                st.session_state.staff_chat_history,
            )
        st.session_state.staff_chat_history = new_history
        st.session_state.staff_chat_display.append(
            {"role": "user", "content": user_input.strip()}
        )
        st.session_state.staff_chat_display.append(
            {"role": "assistant", "content": final_text, "tool_trace": tool_trace}
        )
        st.rerun()

    # Quick-prompt suggestions (only when empty)
    if not st.session_state.staff_chat_display:
        st.markdown("#### 💡 可以這樣問")
        suggestions = [
            "今天有幾筆未處理的 urgent 預警？",
            "列出最近 24 小時有在 LINE 聊天的病患",
            "幫我看 P0001 最近狀況",
            "草擬一則衛教訊息給 P0001 關於高血壓飲食",
        ]
        cols = st.columns(2)
        for i, sug in enumerate(suggestions):
            with cols[i % 2]:
                if st.button(sug, key=f"sug_{i}", width="stretch"):
                    with st.spinner("AI 助手思考中…"):
                        final_text, new_history, tool_trace = _run_agent_turn(
                            sug, st.session_state.staff_chat_history,
                        )
                    st.session_state.staff_chat_history = new_history
                    st.session_state.staff_chat_display.append(
                        {"role": "user", "content": sug}
                    )
                    st.session_state.staff_chat_display.append(
                        {"role": "assistant", "content": final_text, "tool_trace": tool_trace}
                    )
                    st.rerun()
