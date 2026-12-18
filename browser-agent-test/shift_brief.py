"""交班簡報 — 一鍵把過去 N 小時的狀態整理成給下一班的 markdown 報告。

不走 agent loop：先用 agent_tools.shift_snapshot() 抓好所有資料，再做一次
LLM 呼叫把它寫成報告。這樣快、可預測、好測。
"""
from __future__ import annotations

import os
from datetime import datetime

import streamlit as st
from openai import OpenAI

from agent_tools import shift_snapshot


BRIEF_MODEL = (
    os.getenv("BRIEF_MODEL", "").strip()
    or "gpt-6-luna"
)

BRIEF_SYSTEM_PROMPT = """你是健康管理機構的「交班簡報撰寫員」，為下一班的護理師/健康管理師整理狀況。

輸入：過去 N 小時的統計數字、未處理預警清單、活躍病患名單。
輸出：一份簡潔的交班 markdown 報告，內容包含：

### 🚨 必知重點
條列 3-5 項下一班**絕對不能漏看**的事情（通常是 urgent / 未結案 warning）。

### 📊 本班概況
用一兩句概述：預警數、活躍病患數、整體風險等級。

### ⚠️ 未處理預警
列出所有 open alerts，依嚴重度排序。每筆：
- **[嚴重度] 病患姓名 (病號)** — 摘要
  - 病患原話：「...」
  - 建議下一步：...

### 💬 近期活躍病患
簡短列名字 + 訊息數 + 建議是否需要追蹤。

### 🎯 下一班行動建議
3-5 項具體 todo，用 checklist 格式。

準則：
- 一律繁體中文、台灣醫護用語。
- 不下診斷、不開處方。
- 具體、可執行。避免「加強關注」等空話。
- 若資料很少（沒 alert、沒活躍病患），就誠實說「本時段無重大事件」，不要編造。
"""


def _get_client() -> OpenAI | None:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    return OpenAI(api_key=key)


def _generate_brief(hours_back: int) -> tuple[str, dict]:
    """Return (markdown, raw_snapshot). Markdown is '' if LLM fails."""
    snapshot = shift_snapshot(hours_back=hours_back)

    oai = _get_client()
    if not oai:
        return "⚠️ OPENAI_API_KEY 未設定。", snapshot

    import json
    user_content = (
        f"時段：過去 {hours_back} 小時\n"
        f"產生時間：{snapshot['generated_at']}\n\n"
        f"統計：\n{json.dumps(snapshot['counts'], ensure_ascii=False, indent=2)}\n\n"
        f"未處理預警（{len(snapshot['open_alerts'])} 筆）：\n"
        f"{json.dumps(snapshot['open_alerts'], ensure_ascii=False, indent=2)}\n\n"
        f"活躍病患（{len(snapshot['patients_active'])} 位）：\n"
        f"{json.dumps(snapshot['patients_active'], ensure_ascii=False, indent=2)}"
    )
    try:
        resp = oai.chat.completions.create(
            model=BRIEF_MODEL,
            messages=[
                {"role": "system", "content": BRIEF_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            max_completion_tokens=3000,
        )
        md = (resp.choices[0].message.content or "").strip()
        if not md:
            md = "⚠️ AI 回傳空白，請重試或換模型。"
    except Exception as e:
        md = f"⚠️ AI 呼叫失敗：{type(e).__name__}: {e}"
    return md, snapshot


# ── UI ──────────────────────────────────────────────────────────────────────
BRIEF_CSS = """
<style>
.brief-hero {
    background: linear-gradient(135deg, #1e3a8a 0%, #0ea5e9 100%);
    color: #fff;
    border-radius: 16px;
    padding: 18px 24px;
    margin-bottom: 16px;
}
.brief-hero h2 { margin: 0 0 4px; font-weight: 700; }
.brief-hero p  { margin: 0; opacity: .85; font-size: .9rem; }

.brief-stat-grid {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px;
    margin-bottom: 16px;
}
.brief-stat {
    background: #fff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 12px 14px;
    text-align: center;
}
.brief-stat .v {
    font-size: 24px; font-weight: 700;
    color: #1e40af;
}
.brief-stat.urgent .v  { color: #dc2626; }
.brief-stat.warning .v { color: #d97706; }
.brief-stat .l {
    font-size: 11px; color: #64748b;
    margin-top: 2px; letter-spacing: .05em;
    text-transform: uppercase;
}

.brief-report {
    background: #fff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 24px 28px;
    box-shadow: 0 4px 12px rgba(0,0,0,.04);
}
.brief-report h3 {
    color: #1e3a8a;
    margin-top: 1.2em;
    padding-bottom: .3em;
    border-bottom: 1px solid #e2e8f0;
}
</style>
"""


def render_brief_page() -> None:
    st.markdown(BRIEF_CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="brief-hero">'
        '<h2>📊 交班簡報</h2>'
        '<p>AI 自動整理過去 N 小時的病患狀況、未處理預警、建議行動。給下一班用。</p>'
        '</div>',
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns([1, 1, 3])
    with c1:
        hours_back = st.selectbox(
            "時段",
            options=[4, 8, 12, 24, 48],
            index=1,
            format_func=lambda h: f"過去 {h} 小時",
        )
    with c2:
        st.markdown("<div style='padding-top: 1.75rem'></div>", unsafe_allow_html=True)
        generate = st.button("🚀 產生簡報", key="brief_gen", width="stretch")
    with c3:
        st.markdown("<div style='padding-top: 1.75rem'></div>", unsafe_allow_html=True)
        st.caption(f"模型：`{BRIEF_MODEL}`")

    if generate:
        with st.spinner("撰寫交班簡報中…"):
            md, snapshot = _generate_brief(hours_back)
        st.session_state["brief_md"] = md
        st.session_state["brief_snapshot"] = snapshot
        st.session_state["brief_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    if "brief_md" not in st.session_state:
        st.info("👆 選個時段，點「產生簡報」。")
        return

    snapshot = st.session_state["brief_snapshot"]
    counts = snapshot["counts"]

    # Stats cards
    st.markdown(
        f'<div class="brief-stat-grid">'
        f'<div class="brief-stat urgent"><div class="v">{counts["new_urgent"]}</div><div class="l">緊急 · 未處理</div></div>'
        f'<div class="brief-stat warning"><div class="v">{counts["new_warning"]}</div><div class="l">注意 · 未處理</div></div>'
        f'<div class="brief-stat"><div class="v">{counts["new_info"]}</div><div class="l">資訊 · 未處理</div></div>'
        f'<div class="brief-stat"><div class="v">{counts["acked_recent"]}</div><div class="l">本時段已處理</div></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Report body
    st.caption(f"⏱️ 產生於 {st.session_state.get('brief_at', '-')}  ·  時段 過去 {snapshot['window_hours']} 小時")
    st.markdown(st.session_state["brief_md"])

    # Download
    md_blob = (
        f"# 交班簡報 — {st.session_state.get('brief_at', '-')}\n\n"
        f"時段：過去 {snapshot['window_hours']} 小時\n\n"
        f"---\n\n"
        f"{st.session_state['brief_md']}\n"
    )
    st.download_button(
        "📥 下載 Markdown",
        data=md_blob,
        file_name=f"shift_brief_{datetime.now().strftime('%Y%m%d_%H%M')}.md",
        mime="text/markdown",
    )
