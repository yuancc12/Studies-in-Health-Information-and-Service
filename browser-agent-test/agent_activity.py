"""Agent 活動 — Timeline of autonomous AgentAction runs."""
from __future__ import annotations

import json
from datetime import datetime
from html import escape

import streamlit as st

from db import AgentAction, Alert, Patient, session_scope


ACTIVITY_CSS = """
<style>
.agt-hero {
    background: linear-gradient(135deg, #312e81 0%, #4338ca 60%, #0ea5e9 100%);
    color: #fff;
    border-radius: 16px;
    padding: 18px 24px;
    margin-bottom: 16px;
}
.agt-hero h2 { margin: 0 0 4px; font-weight: 700; }
.agt-hero p  { margin: 0; opacity: .85; font-size: .9rem; }

.agt-metric-grid {
    display: grid; grid-template-columns: repeat(4, 1fr);
    gap: 10px; margin-bottom: 16px;
}
.agt-metric {
    background: #fff; border: 1px solid #e2e8f0;
    border-radius: 10px; padding: 12px 14px; text-align: center;
}
.agt-metric .v { font-size: 24px; font-weight: 700; color: #4338ca; }
.agt-metric.running .v { color: #0ea5e9; }
.agt-metric.failed  .v { color: #dc2626; }
.agt-metric .l { font-size: 11px; color: #64748b; margin-top: 2px; text-transform: uppercase; }

.agt-card {
    background: #fff;
    border: 1px solid #e2e8f0;
    border-left: 6px solid var(--sev, #94a3b8);
    border-radius: 12px;
    padding: 14px 18px;
    margin-bottom: 12px;
    box-shadow: 0 2px 6px rgba(0,0,0,.04);
}
.agt-card.urgent  { --sev: #dc2626; }
.agt-card.warning { --sev: #d97706; }
.agt-card.info    { --sev: #2563eb; }

.agt-head {
    display: flex; align-items: center; gap: 10px;
    margin-bottom: 10px; flex-wrap: wrap;
}
.agt-status {
    font-size: 11px; font-weight: 800; padding: 3px 10px;
    border-radius: 999px; color: #fff; letter-spacing: .05em;
}
.agt-status.running   { background: #0ea5e9; animation: pulse 1.6s ease infinite; }
.agt-status.completed { background: #16a34a; }
.agt-status.failed    { background: #dc2626; }
@keyframes pulse { 0%,100%{opacity:1;} 50%{opacity:.5;} }

.agt-sev-pill {
    font-size: 11px; font-weight: 700; padding: 3px 10px;
    border-radius: 999px;
}
.agt-sev-pill.urgent  { background: #fef2f2; color: #dc2626; }
.agt-sev-pill.warning { background: #fffbeb; color: #d97706; }
.agt-sev-pill.info    { background: #eff6ff; color: #2563eb; }

.agt-patient { font-weight: 700; color: #0f172a; font-size: 14px; }
.agt-ts { margin-left: auto; font-size: 11px; color: #94a3b8; }

.agt-summary {
    background: #f0fdf4;
    border: 1px solid #bbf7d0;
    border-left: 4px solid #16a34a;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 13px; line-height: 1.6; color: #14532d;
    margin-bottom: 10px;
}
.agt-summary .lbl {
    font-size: 10px; font-weight: 800; color: #166534;
    letter-spacing: .05em; display: block; margin-bottom: 4px;
}
.agt-summary.need-human {
    background: #fff7ed;
    border-color: #fed7aa;
    border-left-color: #ea580c;
    color: #7c2d12;
}
.agt-summary.need-human .lbl { color: #9a3412; }

.agt-trace-box {
    background: #0f172a;
    color: #e2e8f0;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 12px; font-family: 'Consolas', monospace;
    line-height: 1.5;
    max-height: 420px; overflow-y: auto;
}
.agt-trace-step {
    padding: 6px 0;
    border-bottom: 1px dashed rgba(255,255,255,.08);
}
.agt-trace-step:last-child { border-bottom: none; }
.agt-trace-tool { color: #fcd34d; font-weight: 700; }
.agt-trace-iter { color: #94a3b8; font-size: 10px; margin-right: 6px; }
.agt-trace-args { color: #cbd5e1; }
.agt-trace-res  { color: #86efac; margin-top: 3px; }
.agt-trace-err  { color: #fca5a5; margin-top: 3px; }

.agt-plan {
    background: #eff6ff;
    border-left: 3px solid #60a5fa;
    padding: 8px 12px;
    border-radius: 6px;
    font-size: 12px; color: #1e3a8a;
    margin-bottom: 8px;
}
.agt-plan .lbl {
    font-size: 10px; font-weight: 800; color: #1e40af;
    display: block; margin-bottom: 3px;
}

.agt-empty {
    text-align: center; padding: 4rem 2rem;
    color: #94a3b8; background: #f8fafc;
    border: 1px dashed #cbd5e1; border-radius: 14px;
}
.agt-empty .ico { font-size: 3rem; margin-bottom: .8rem; }
</style>
"""


def _fmt_ts(ts: datetime | None) -> str:
    return ts.strftime("%Y-%m-%d %H:%M:%S") if ts else "-"


def _fmt_duration(started: datetime | None, finished: datetime | None) -> str:
    if not started:
        return "-"
    end = finished or datetime.now()
    delta = (end - started).total_seconds()
    if delta < 60:
        return f"{delta:.1f}s"
    return f"{int(delta // 60)}m {int(delta % 60)}s"


def _fetch_rows() -> list[dict]:
    with session_scope() as s:
        rows = (
            s.query(AgentAction, Patient, Alert)
            .join(Patient, AgentAction.patient_id == Patient.patient_id)
            .outerjoin(Alert, AgentAction.alert_id == Alert.alert_id)
            .order_by(AgentAction.agent_action_id.desc())
            .limit(50)
            .all()
        )
        return [
            {
                "action_id": a.agent_action_id,
                "alert_id": a.alert_id,
                "patient_name": p.name,
                "patient_no": p.patient_no,
                "severity": a.severity or "info",
                "status": a.status,
                "plan": a.plan,
                "trace": a.trace,
                "final_summary": a.final_summary,
                "model": a.model,
                "created_at": a.created_at,
                "finished_at": a.finished_at,
                "alert_summary": al.summary if al else None,
            }
            for a, p, al in rows
        ]


def _fetch_counts() -> dict:
    with session_scope() as s:
        running = s.query(AgentAction).filter(AgentAction.status == "running").count()
        completed = s.query(AgentAction).filter(AgentAction.status == "completed").count()
        failed = s.query(AgentAction).filter(AgentAction.status == "failed").count()
        total = s.query(AgentAction).count()
    return {"running": running, "completed": completed, "failed": failed, "total": total}


def _render_trace(trace_json: str | None) -> None:
    if not trace_json:
        st.markdown('<div class="agt-trace-box">（無執行軌跡）</div>', unsafe_allow_html=True)
        return
    try:
        trace = json.loads(trace_json)
    except Exception:
        st.markdown(
            f'<div class="agt-trace-box">無法解析 trace JSON</div>',
            unsafe_allow_html=True,
        )
        return

    steps_html = []
    for step in trace:
        name = step.get("name", "?")
        itr = step.get("iteration", "?")
        args = json.dumps(step.get("args", {}), ensure_ascii=False, default=str)
        res = step.get("result", {})
        is_err = isinstance(res, dict) and (res.get("error") or res.get("ok") is False)
        res_short = json.dumps(res, ensure_ascii=False, default=str, indent=2)[:600]
        res_cls = "agt-trace-err" if is_err else "agt-trace-res"
        steps_html.append(
            f'<div class="agt-trace-step">'
            f'<span class="agt-trace-iter">#{itr}</span>'
            f'<span class="agt-trace-tool">🔧 {escape(name)}</span>'
            f'<span class="agt-trace-args">({escape(args[:200])})</span>'
            f'<div class="{res_cls}">↳ {escape(res_short)}</div>'
            f'</div>'
        )
    st.markdown(
        f'<div class="agt-trace-box">{"".join(steps_html) or "（無步驟）"}</div>',
        unsafe_allow_html=True,
    )


def _render_card(row: dict) -> None:
    sev = row["severity"] or "info"
    status = row["status"]
    needs_human = "需人工介入" in (row.get("final_summary") or "")

    st.markdown(
        f'<div class="agt-card {sev}">'
        f'<div class="agt-head">'
        f'  <span class="agt-status {status}">{status.upper()}</span>'
        f'  <span class="agt-sev-pill {sev}">{sev.upper()}</span>'
        f'  <span class="agt-patient">{escape(row["patient_name"])} · {escape(row["patient_no"])}</span>'
        f'  <span class="agt-ts">#{row["action_id"]}  ·  {_fmt_ts(row["created_at"])}  ·  耗時 {_fmt_duration(row["created_at"], row["finished_at"])}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if row.get("alert_summary"):
        st.markdown(
            f'<div style="font-size:13px;color:#475569;margin-bottom:8px;">'
            f'📌 <b>觸發預警：</b>{escape(row["alert_summary"])}</div>',
            unsafe_allow_html=True,
        )

    if row.get("plan"):
        st.markdown(
            f'<div class="agt-plan">'
            f'<span class="lbl">🎯 AGENT 初步計畫</span>'
            f'{escape(row["plan"])}'
            f'</div>',
            unsafe_allow_html=True,
        )

    if row.get("final_summary"):
        cls = "agt-summary need-human" if needs_human else "agt-summary"
        st.markdown(
            f'<div class="{cls}">'
            f'<span class="lbl">📋 AGENT 總結 {"· 需人工介入" if needs_human else ""}</span>'
            f'{escape(row["final_summary"])}'
            f'</div>',
            unsafe_allow_html=True,
        )

    with st.expander(f"🔍 執行軌跡（{row['model'] or '?'}）"):
        _render_trace(row["trace"])

    st.markdown("</div>", unsafe_allow_html=True)


def render_agent_activity_page() -> None:
    st.markdown(ACTIVITY_CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="agt-hero">'
        '<h2>🧠 Agent 活動</h2>'
        '<p>每筆預警觸發後，AI Agent 自主處置的完整軌跡。看它做了什麼、為什麼、是否需要你介入。</p>'
        '</div>',
        unsafe_allow_html=True,
    )

    try:
        counts = _fetch_counts()
        rows = _fetch_rows()
    except Exception as e:
        st.error(
            f"❌ 讀取 AgentAction 失敗：{type(e).__name__}: {e}\n\n"
            "若訊息是「Invalid object name 'AgentAction'」，請重啟 webhook.py — 它會自動建表。"
        )
        return

    st.markdown(
        f'<div class="agt-metric-grid">'
        f'<div class="agt-metric running"><div class="v">{counts["running"]}</div><div class="l">執行中</div></div>'
        f'<div class="agt-metric"><div class="v">{counts["completed"]}</div><div class="l">已完成</div></div>'
        f'<div class="agt-metric failed"><div class="v">{counts["failed"]}</div><div class="l">失敗</div></div>'
        f'<div class="agt-metric"><div class="v">{counts["total"]}</div><div class="l">總執行次數</div></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns([1, 5])
    with c1:
        if st.button("🔄 重新整理", key="agt_refresh", width="stretch"):
            st.rerun()

    if not rows:
        st.markdown(
            '<div class="agt-empty">'
            '<div class="ico">🧠</div>'
            'Agent 還沒執行過。病患在 LINE 傳出會觸發預警的訊息時，Agent 會自動啟動並留下紀錄。'
            '</div>',
            unsafe_allow_html=True,
        )
        return

    st.markdown(f"**{len(rows)} 筆紀錄**（顯示最近 50 筆）")
    for row in rows:
        _render_card(row)
