"""
Browser-Use AI Agent — Streamlit UI
Multi-agent architecture:
  Planner   → breaks the user goal into browsing steps (pure LLM)
  Browser   → executes steps in headless Chromium (browser-use)
  Analyst   → synthesises raw results into a clean answer (pure LLM)
"""

import asyncio
import os
import queue as stdlib_queue
import threading

import nest_asyncio
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from agent_activity import render_agent_activity_page  # noqa: E402
from alert_ui import count_new_alerts, render_alert_page  # noqa: E402
from chat_ui import render_chat_page  # noqa: E402
from patient_ui import render_patient_page  # noqa: E402
from shift_brief import render_brief_page  # noqa: E402
from staff_chat import render_staff_chat_page  # noqa: E402

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# ── page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="健康管理 AI 助手 · HealthAgent",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ──────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Space+Grotesk:wght@500;600;700&display=swap');

:root {
    --bg: #fafaf9;
    --card: #ffffff;
    --border: #e5e7eb;
    --border-soft: #f1f5f9;
    --text: #0f172a;
    --text-muted: #64748b;
    --text-faint: #94a3b8;
    --navy: #1e3a8a;
    --blue-deep: #1e40af;
    --blue: #2563eb;
    --blue-light: #60a5fa;
    --sky: #0ea5e9;
    --gold: #fbbf24;
    --gold-rich: #d97706;
    --gold-light: #fde68a;
    --primary: #1e40af;
    --accent: #fbbf24;
}

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, sans-serif !important;
    color: var(--text);
}
.main .block-container { padding-top: 2rem; max-width: 1200px; }

/* ── HERO ───────────────────────────────────────────── */
.hero {
    background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 50%, #fbbf24 100%);
    border-radius: 24px;
    padding: 3rem 3.5rem;
    margin-bottom: 2rem;
    color: #fff;
    position: relative;
    overflow: hidden;
    box-shadow: 0 25px 60px -15px rgba(30, 58, 138, 0.45),
                0 0 0 1px rgba(255,255,255,0.05);
}
.hero::before {
    content: "";
    position: absolute; top: -40%; right: -10%;
    width: 500px; height: 500px;
    background: radial-gradient(circle, rgba(255,255,255,0.25) 0%, transparent 60%);
    animation: float 10s ease-in-out infinite;
}
.hero::after {
    content: "";
    position: absolute; bottom: -30%; left: -5%;
    width: 400px; height: 400px;
    background: radial-gradient(circle, rgba(255,255,255,0.15) 0%, transparent 60%);
    animation: float 12s ease-in-out infinite reverse;
}
@keyframes float {
    0%,100% { transform: translate(0,0) scale(1); }
    50%     { transform: translate(-30px,20px) scale(1.1); }
}
.hero h1 {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 2.6rem; font-weight: 700;
    margin: 0 0 .5rem; letter-spacing: -1px;
    position: relative; z-index: 1;
}
.hero p {
    font-size: 1rem; color: rgba(255,255,255,0.88);
    margin: 0; max-width: 600px; line-height: 1.6;
    position: relative; z-index: 1;
}
.badge {
    display: inline-flex; align-items: center; gap: .45rem;
    background: rgba(255,255,255,0.18);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(255,255,255,0.3);
    border-radius: 999px;
    padding: .35rem 1rem;
    font-size: .78rem; font-weight: 500;
    color: #fff; margin-bottom: 1.2rem;
    position: relative; z-index: 1;
}
.badge-dot {
    width: 6px; height: 6px; border-radius: 50%;
    background: #4ade80;
    box-shadow: 0 0 0 4px rgba(74,222,128,0.3);
    animation: pulse 2s ease-in-out infinite;
}
@keyframes pulse {
    0%,100% { opacity: 1; }
    50%     { opacity: 0.4; }
}

/* ── AGENT CARDS ────────────────────────────────────── */
.agent-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 1rem; margin-bottom: 2rem;
}
.agent-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 1.25rem 1.4rem;
    position: relative; overflow: hidden;
    transition: all .3s cubic-bezier(.4,0,.2,1);
}
.agent-card::before {
    content: "";
    position: absolute; top: 0; left: 0; right: 0;
    height: 3px;
    background: var(--accent, #e5e7eb);
    transition: height .3s;
}
.agent-card.planner { --accent: linear-gradient(90deg, #1e3a8a, #2563eb); }
.agent-card.browser { --accent: linear-gradient(90deg, #2563eb, #0ea5e9); }
.agent-card.analyst { --accent: linear-gradient(90deg, #d97706, #fbbf24); }
.agent-card.active {
    transform: translateY(-3px);
    box-shadow: 0 20px 40px -15px rgba(30, 58, 138, 0.25);
}
.agent-card.active::before { height: 5px; }
.agent-card.done { background: #fffbeb; border-color: #fcd34d; }
.agent-card.waiting { opacity: 0.55; }

.agent-icon-wrap {
    width: 48px; height: 48px;
    display: flex; align-items: center; justify-content: center;
    border-radius: 14px;
    font-size: 1.5rem;
    margin-bottom: .75rem;
    background: #dbeafe;
}
.agent-card.browser .agent-icon-wrap { background: #e0f2fe; }
.agent-card.analyst .agent-icon-wrap { background: #fef3c7; }
.agent-card.active .agent-icon-wrap { animation: shimmer 1.5s ease-in-out infinite; }
@keyframes shimmer {
    0%,100% { box-shadow: 0 0 0 0 rgba(30,58,138,0.4); }
    50%     { box-shadow: 0 0 0 10px rgba(30,58,138,0); }
}

.agent-card .name {
    font-weight: 700; font-size: .95rem; color: var(--text);
    margin-bottom: .2rem;
    font-family: 'Space Grotesk', sans-serif;
}
.agent-card .desc {
    font-size: .78rem; color: var(--text-muted);
    margin-bottom: .5rem; line-height: 1.4;
}
.status-pill {
    display: inline-flex; align-items: center; gap: .35rem;
    font-size: .72rem; font-weight: 600;
    padding: .25rem .65rem; border-radius: 999px;
}
.status-pill.waiting { background: #f1f5f9; color: #64748b; }
.status-pill.active  { background: #dbeafe; color: #1e40af; }
.status-pill.done    { background: #fef3c7; color: #b45309; }
.status-dot {
    width: 5px; height: 5px; border-radius: 50%;
    background: currentColor;
}
.status-pill.active .status-dot { animation: pulse 1s ease infinite; }

/* ── STEP CARDS ─────────────────────────────────────── */
.steps-wrap { margin-top: .5rem; }
.step-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-left: 3px solid var(--primary);
    border-radius: 12px;
    padding: 1rem 1.25rem;
    margin-bottom: .75rem;
    display: flex; gap: 1rem;
    animation: slideIn .4s cubic-bezier(.4,0,.2,1);
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    transition: all .2s;
}
.step-card:hover {
    box-shadow: 0 8px 20px -8px rgba(30,58,138,0.15);
    transform: translateX(2px);
}
@keyframes slideIn {
    from { opacity: 0; transform: translateX(-10px); }
    to   { opacity: 1; transform: translateX(0); }
}
.step-num {
    min-width: 32px; height: 32px;
    background: linear-gradient(135deg, #1e40af, #60a5fa);
    color: #fff;
    border-radius: 50%;
    display: flex; align-items: center; justify-content: center;
    font-size: .8rem; font-weight: 700;
    box-shadow: 0 4px 10px -2px rgba(30,58,138,0.4);
    flex-shrink: 0;
}
.step-body { flex: 1; min-width: 0; }
.step-action {
    font-size: .92rem; color: var(--text); font-weight: 600;
    margin-bottom: .25rem;
    word-wrap: break-word;
}
.step-url {
    font-size: .78rem; color: var(--blue);
    margin-top: .3rem; word-break: break-all;
    display: inline-flex; align-items: center; gap: .3rem;
    background: #eff6ff; padding: .2rem .55rem;
    border-radius: 6px;
}
.step-result {
    font-size: .82rem; color: var(--text-muted);
    margin-top: .4rem; line-height: 1.5;
    padding: .5rem .75rem; background: var(--border-soft);
    border-radius: 6px;
}

/* ── PLAN BOX ───────────────────────────────────────── */
.plan-box {
    background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
    border: 1px solid #bfdbfe;
    border-radius: 16px;
    padding: 1.4rem 1.6rem;
    margin-bottom: 1.5rem;
}
.plan-box-header {
    font-family: 'Space Grotesk', sans-serif;
    font-weight: 700; font-size: 1.05rem;
    color: #1e3a8a;
    margin-bottom: .75rem;
    display: flex; align-items: center; gap: .5rem;
}
.plan-box-body {
    font-size: .92rem; color: #4b5563;
    line-height: 1.7; white-space: pre-wrap;
    font-family: 'Inter', sans-serif;
}

/* ── RESULT BOX ─────────────────────────────────────── */
.result-box {
    background: linear-gradient(135deg, #fffbeb 0%, #fef3c7 100%);
    border: 1px solid #fcd34d;
    border-radius: 20px;
    padding: 1.8rem 2rem;
    position: relative;
    box-shadow: 0 10px 40px -15px rgba(217, 119, 6, 0.3);
    margin-top: 1rem;
}
.result-box::before {
    content: "📋";
    position: absolute; top: -14px; left: 1.6rem;
    background: #fff; padding: 0 .5rem;
    font-size: 1.3rem;
}
.result-box h3 {
    font-family: 'Space Grotesk', sans-serif;
    color: #92400e; margin: 0 0 .9rem;
    font-size: 1.25rem; font-weight: 700;
}
.result-box-body {
    color: #451a03; font-size: .98rem;
    line-height: 1.75;
}

/* ── BROWSER VIEWPORT PREVIEW ───────────────────────── */
.browser-preview {
    background: #fff;
    border-radius: 14px;
    box-shadow: 0 25px 60px -15px rgba(30, 58, 138, 0.35),
                0 0 0 1px rgba(30, 58, 138, 0.08);
    overflow: hidden;
    margin: 1.5rem 0 2rem;
    animation: fadeIn .4s ease;
}
.bp-chrome {
    background: linear-gradient(180deg, #f1f5f9 0%, #e2e8f0 100%);
    padding: 10px 14px;
    display: flex; align-items: center; gap: 10px;
    border-bottom: 1px solid #cbd5e1;
}
.bp-dots { display: flex; gap: 6px; }
.bp-dot { width: 12px; height: 12px; border-radius: 50%; }
.bp-dot.red { background: #ef4444; }
.bp-dot.yellow { background: #f59e0b; }
.bp-dot.green { background: #22c55e; }
.bp-urlbar {
    flex: 1;
    background: #fff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: .35rem .8rem;
    font-size: .78rem;
    color: var(--text-muted);
    font-family: 'Inter', monospace;
    display: flex; align-items: center; gap: .4rem;
    min-width: 0;
}
.bp-urlbar-icon { color: #10b981; }
.bp-urlbar-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bp-live-badge {
    display: inline-flex; align-items: center; gap: .3rem;
    background: #ef4444; color: #fff;
    font-size: .68rem; font-weight: 700;
    padding: .2rem .55rem; border-radius: 999px;
    letter-spacing: .5px;
}
.bp-live-badge.done { background: #22c55e; }
.bp-live-dot {
    width: 6px; height: 6px; border-radius: 50%;
    background: #fff;
    animation: pulse .9s ease infinite;
}
.bp-live-badge.done .bp-live-dot { animation: none; }

.bp-viewport {
    background: linear-gradient(180deg, #fafbfc 0%, #f0f4f9 100%);
    min-height: 320px;
    padding: 2.5rem 2rem;
    display: flex; align-items: center; justify-content: center;
    position: relative; overflow: hidden;
}
.bp-viewport.live { padding: 0; background: #f8fafc; min-height: 320px; }
.browser-preview.no-bottom { border-radius: 14px 14px 0 0; margin-bottom: 0; }
.browser-preview.no-top    { border-radius: 0 0 14px 14px; margin-top: 0; box-shadow: none; }
.bp-stage-only {
    background: linear-gradient(180deg, #fafbfc 0%, #f0f4f9 100%);
    min-height: 320px;
    padding: 2.5rem 2rem;
    display: flex; align-items: center; justify-content: center;
    position: relative; overflow: hidden;
    border-left: 1px solid #e5e7eb;
    border-right: 1px solid #e5e7eb;
}
[data-testid="stImage"] img {
    border-radius: 0 !important;
    border-left: 1px solid #e5e7eb;
    border-right: 1px solid #e5e7eb;
    box-shadow: none !important;
    margin: 0 !important;
}
.bp-screenshot {
    width: 100%; height: auto;
    display: block;
    animation: none;
}
.bp-overlay-info {
    position: absolute; bottom: 10px; left: 10px;
    background: rgba(0,0,0,0.72);
    color: #fff;
    padding: .25rem .65rem;
    border-radius: 6px;
    font-size: .72rem;
    font-family: 'Inter', monospace;
    max-width: 70%;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    backdrop-filter: blur(6px);
}
.bp-viewport::before {
    content: "";
    position: absolute; inset: 0;
    background-image:
        radial-gradient(circle at 20% 30%, rgba(30, 64, 175, 0.08) 0%, transparent 50%),
        radial-gradient(circle at 80% 70%, rgba(251, 191, 36, 0.08) 0%, transparent 50%);
    pointer-events: none;
}
.bp-stage-current {
    text-align: center; position: relative; z-index: 1;
    max-width: 480px;
}
.bp-stage-icon-big {
    width: 76px; height: 76px;
    border-radius: 24px;
    background: linear-gradient(135deg, #1e40af 0%, #2563eb 50%, #fbbf24 100%);
    display: flex; align-items: center; justify-content: center;
    font-size: 2.2rem;
    margin: 0 auto 1.2rem;
    box-shadow: 0 15px 35px -8px rgba(30, 58, 138, 0.45);
    animation: shimmer 1.8s ease infinite;
}
.bp-stage-icon-big.done {
    background: linear-gradient(135deg, #d97706 0%, #fbbf24 100%);
    animation: none;
}
.bp-stage-title {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 1.35rem; font-weight: 700;
    color: #1e3a8a; margin-bottom: .4rem;
}
.bp-stage-sub {
    font-size: .92rem; color: var(--text-muted);
    line-height: 1.6;
}
.bp-progress {
    display: flex; gap: .4rem; margin-top: 1.5rem;
    justify-content: center;
}
.bp-step-pip {
    width: 36px; height: 6px;
    border-radius: 999px;
    background: #e2e8f0;
    transition: all .3s;
}
.bp-step-pip.active {
    background: linear-gradient(90deg, #1e40af, #fbbf24);
    animation: pulse 1.2s ease infinite;
}
.bp-step-pip.done {
    background: #d97706;
}
.bp-footer {
    background: #f8fafc;
    padding: .7rem 1.2rem;
    border-top: 1px solid #e2e8f0;
    font-size: .78rem; color: var(--text-muted);
    display: flex; justify-content: space-between; align-items: center;
}
.bp-footer-stat { display: inline-flex; align-items: center; gap: .35rem; }
.bp-footer-val {
    font-weight: 700; color: #1e40af;
    font-family: 'Space Grotesk', sans-serif;
}

/* ── FLOATING MINI-PLAYER (YouTube-style PiP) ───────── */
.mini-player {
    position: fixed;
    bottom: 24px;
    right: 24px;
    width: 380px;
    background: #0f172a;
    border-radius: 14px;
    overflow: hidden;
    box-shadow: 0 30px 80px -15px rgba(0,0,0,0.55),
                0 0 0 1px rgba(255,255,255,0.08);
    z-index: 9999;
    transition: width .3s cubic-bezier(.4,0,.2,1),
                transform .25s, opacity .25s;
    animation: mpSlideIn .35s cubic-bezier(.4,0,.2,1);
    cursor: zoom-in;
}
.mini-player.mp-expanded {
    width: min(760px, 70vw);
    cursor: zoom-out;
}
@keyframes mpSlideIn {
    from { transform: translateY(40px) scale(.95); opacity: 0; }
    to   { transform: translateY(0) scale(1); opacity: 1; }
}
.mini-player:hover { transform: translateY(-3px); }
.mini-player.mp-expanded:hover { transform: translateY(-3px); }
.mp-expand-btn {
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.12);
    color: #cbd5e1;
    font-size: .7rem;
    padding: .15rem .55rem;
    border-radius: 6px;
    cursor: pointer;
    transition: background .15s;
    font-weight: 600;
}
.mp-expand-btn:hover {
    background: rgba(255,255,255,0.15);
    color: #fff;
}
.mp-head {
    padding: 8px 12px;
    background: linear-gradient(90deg, #1e293b 0%, #0f172a 100%);
    display: flex; align-items: center; gap: 8px;
    border-bottom: 1px solid rgba(255,255,255,0.08);
}
.mp-live {
    display: inline-flex; align-items: center; gap: .3rem;
    background: #ef4444; color: #fff;
    font-size: .64rem; font-weight: 800;
    padding: .15rem .5rem; border-radius: 999px;
    letter-spacing: .5px;
}
.mp-live.done { background: #22c55e; }
.mp-live-dot {
    width: 5px; height: 5px; border-radius: 50%;
    background: #fff; animation: pulse .9s ease infinite;
}
.mp-live.done .mp-live-dot { animation: none; }
.mp-url {
    flex: 1; min-width: 0;
    font-size: .68rem;
    color: #cbd5e1;
    font-family: 'Inter', monospace;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.mp-body {
    background: #000;
    min-height: 220px;
    display: flex; align-items: center; justify-content: center;
    position: relative;
}
.mp-body img {
    width: 100%; height: auto; display: block;
}
.mp-placeholder {
    color: #64748b; font-size: .78rem;
    padding: 2.5rem 1rem; text-align: center;
    line-height: 1.5;
}
.mp-placeholder .dots::after {
    content: ""; display: inline-block; width: 1em;
    animation: mpDots 1.4s steps(4) infinite;
}
@keyframes mpDots {
    0%   { content: ""; }
    25%  { content: "."; }
    50%  { content: ".."; }
    75%  { content: "..."; }
    100% { content: ""; }
}
.mp-foot {
    padding: 6px 12px;
    background: #0f172a;
    display: flex; justify-content: space-between;
    font-size: .68rem; color: #94a3b8;
    border-top: 1px solid rgba(255,255,255,0.05);
}
.mp-foot .v { color: #fcd34d; font-weight: 700; }

/* ── DISCLAIMER ─────────────────────────────────────── */
.disclaimer {
    background: linear-gradient(90deg, #fef3c7 0%, #fde68a 100%);
    border-left: 4px solid #d97706;
    padding: .75rem 1.25rem;
    border-radius: 10px;
    margin-bottom: 1.8rem;
    font-size: .85rem;
    color: #78350f;
    line-height: 1.6;
}
.disclaimer strong { color: #92400e; }

/* ── SECTION HEADERS ────────────────────────────────── */
.section-head {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 1.1rem; font-weight: 700;
    color: var(--text); margin: 1.5rem 0 .8rem;
    display: flex; align-items: center; gap: .5rem;
}
.section-head::after {
    content: "";
    flex: 1; height: 1px;
    background: linear-gradient(90deg, var(--border), transparent);
}

/* ── SIDEBAR ────────────────────────────────────────── */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0f172a 0%, #1e3a8a 100%) !important;
}
section[data-testid="stSidebar"] * { color: #e2e8f0 !important; }
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3 {
    font-family: 'Space Grotesk', sans-serif;
    color: #fff !important;
}
section[data-testid="stSidebar"] strong { color: #fde68a !important; }
section[data-testid="stSidebar"] code {
    background: rgba(251,191,36,0.15) !important;
    color: #fcd34d !important;
    padding: .15rem .4rem; border-radius: 4px;
}

/* ── SIDEBAR widgets (selectbox / slider) ──────────────
   The global `section[data-testid="stSidebar"] *` rule forces every text
   to #e2e8f0, which turns white-on-white inside Streamlit's own widget
   baseplates. Re-assert dark text on light widget surfaces below. */
section[data-testid="stSidebar"] label p,
section[data-testid="stSidebar"] label span,
section[data-testid="stSidebar"] label {
    color: #fde68a !important;        /* widget labels on dark bg */
    font-weight: 600 !important;
}
section[data-testid="stSidebar"] [data-baseweb="select"] > div {
    background: #ffffff !important;
    border-radius: 10px !important;
    border: 1px solid rgba(255,255,255,0.2) !important;
}
section[data-testid="stSidebar"] [data-baseweb="select"] *,
section[data-testid="stSidebar"] [data-baseweb="select"] div,
section[data-testid="stSidebar"] [data-baseweb="select"] span,
section[data-testid="stSidebar"] [data-baseweb="select"] input {
    color: #0f172a !important;        /* selected value — dark on white */
}
section[data-testid="stSidebar"] [data-baseweb="select"] svg {
    fill: #0f172a !important;
}
/* Closed-select value pill — attack every inner wrapper Streamlit renders */
section[data-testid="stSidebar"] div[data-baseweb="select"] > div > div,
section[data-testid="stSidebar"] div[data-baseweb="select"] [class*="valueContainer"],
section[data-testid="stSidebar"] div[data-baseweb="select"] [class*="singleValue"],
section[data-testid="stSidebar"] div[data-baseweb="select"] [class*="Input"] {
    color: #0f172a !important;
    -webkit-text-fill-color: #0f172a !important;
}

/* Opened dropdown — rendered at document root so sidebar * rule does NOT reach it,
   but Streamlit still forces white. Use body-scope + listbox role to win specificity. */
body div[data-baseweb="popover"],
body div[data-baseweb="popover"] ul,
body div[data-baseweb="popover"] [role="listbox"] {
    background: #ffffff !important;
    border-radius: 10px !important;
    box-shadow: 0 10px 30px -5px rgba(0,0,0,0.25) !important;
}
body div[data-baseweb="popover"] li,
body div[data-baseweb="popover"] [role="option"],
body div[data-baseweb="popover"] [role="option"] * {
    color: #0f172a !important;
    -webkit-text-fill-color: #0f172a !important;
    background: #ffffff !important;
}
body div[data-baseweb="popover"] [role="option"]:hover,
body div[data-baseweb="popover"] [role="option"]:hover *,
body div[data-baseweb="popover"] [role="option"][aria-selected="true"],
body div[data-baseweb="popover"] [role="option"][aria-selected="true"] * {
    background: #eff6ff !important;
    color: #1e40af !important;
    -webkit-text-fill-color: #1e40af !important;
}
/* slider — number labels on gradient track */
section[data-testid="stSidebar"] [data-testid="stSlider"] [data-baseweb="slider"] div {
    color: #fff !important;
}
section[data-testid="stSidebar"] [data-testid="stSlider"] [role="slider"] {
    background: #fbbf24 !important;
    border-color: #fde68a !important;
}
/* Alerts (st.success / st.error / st.info) inside sidebar — the global
   force-light rule above washes out alert text (green-on-green etc).
   Re-assert strong colors for the alert box. */
section[data-testid="stSidebar"] [data-testid="stAlert"] {
    background: rgba(255,255,255,0.08) !important;
    border: 1px solid rgba(255,255,255,0.15) !important;
    border-radius: 10px !important;
}
section[data-testid="stSidebar"] [data-testid="stAlert"] *,
section[data-testid="stSidebar"] [data-testid="stAlert"] p,
section[data-testid="stSidebar"] [data-testid="stAlert"] span {
    color: #fde68a !important;      /* bright gold on dark navy — high contrast */
    font-weight: 600 !important;
}
section[data-testid="stSidebar"] [data-testid="stNotificationContentSuccess"],
section[data-testid="stSidebar"] [data-testid="stNotificationContentSuccess"] * {
    color: #4ade80 !important;      /* green for success */
}
section[data-testid="stSidebar"] [data-testid="stNotificationContentError"],
section[data-testid="stSidebar"] [data-testid="stNotificationContentError"] * {
    color: #fca5a5 !important;      /* red for error */
}
section[data-testid="stSidebar"] [data-testid="stAlert"] svg {
    fill: currentColor !important;
}
/* Text input (st.text_input) inside sidebar — same force-dark-on-white
   trick as the selectbox above, applied to BaseWeb's input primitive. */
section[data-testid="stSidebar"] [data-baseweb="input"] {
    background: #ffffff !important;
    border-radius: 10px !important;
    border: 1px solid rgba(255,255,255,0.2) !important;
}
section[data-testid="stSidebar"] [data-baseweb="input"] input,
section[data-testid="stSidebar"] [data-baseweb="input"] input[type="text"],
section[data-testid="stSidebar"] [data-baseweb="input"] > div,
section[data-testid="stSidebar"] [data-baseweb="base-input"] input {
    color: #0f172a !important;
    -webkit-text-fill-color: #0f172a !important;
    background: #ffffff !important;
    caret-color: #1e40af !important;
}
section[data-testid="stSidebar"] [data-baseweb="input"] input::placeholder {
    color: #94a3b8 !important;
    -webkit-text-fill-color: #94a3b8 !important;
    opacity: 1 !important;
}

/* ── BUTTON ─────────────────────────────────────────── */
.stButton > button {
    background: linear-gradient(135deg, #1e40af 0%, #2563eb 50%, #fbbf24 100%) !important;
    color: #fff !important; border: none !important;
    border-radius: 12px !important;
    padding: .75rem 2rem !important;
    font-weight: 700 !important; font-size: 1rem !important;
    letter-spacing: .3px;
    box-shadow: 0 8px 20px -5px rgba(30,58,138,0.5) !important;
    transition: all .25s cubic-bezier(.4,0,.2,1) !important;
    height: 100px !important;
    width: 100% !important;
}
.stButton > button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 12px 28px -5px rgba(30,58,138,0.65) !important;
}
.stButton > button:active { transform: translateY(0) !important; }

/* ── TEXTAREA ───────────────────────────────────────── */
.stTextArea textarea {
    background: #fff !important;
    color: var(--text) !important;
    border: 2px solid var(--border) !important;
    border-radius: 14px !important;
    font-size: 1rem !important;
    padding: 1rem !important;
    transition: all .2s !important;
}
.stTextArea textarea:focus {
    border-color: var(--primary) !important;
    box-shadow: 0 0 0 4px rgba(30,58,138,0.1) !important;
}

/* ── ALERTS & INFO ──────────────────────────────────── */
.stAlert { border-radius: 12px !important; border: none !important; }

/* ── IMAGES (SCREENSHOTS) ───────────────────────────── */
[data-testid="stImage"] img {
    border-radius: 12px;
    border: 1px solid var(--border);
    box-shadow: 0 10px 30px -10px rgba(0,0,0,0.15);
    transition: all .3s;
}
[data-testid="stImage"] img:hover {
    transform: scale(1.02);
    box-shadow: 0 20px 40px -10px rgba(30,58,138,0.25);
}

/* ── LABEL ──────────────────────────────────────────── */
.input-label {
    font-family: 'Space Grotesk', sans-serif;
    font-weight: 700; font-size: 1.15rem;
    color: var(--text); margin: 0 0 .5rem;
    display: flex; align-items: center; gap: .5rem;
}
.input-hint {
    font-size: .82rem; color: var(--text-muted);
    margin-bottom: .75rem;
}
</style>
""", unsafe_allow_html=True)


# ── agent runner ─────────────────────────────────────────────────────────────

def run_agent_in_thread(task: str, step_q: stdlib_queue.Queue, model: str, max_steps: int):
    """Runs the full multi-agent pipeline in a background thread."""
    nest_asyncio.apply()

    async def _run():
        from openai import OpenAI
        from browser_use import Agent, Browser, ChatOpenAI

        oai = OpenAI(api_key=OPENAI_API_KEY)

        # ── 1. Planner ───────────────────────────────────────────────────
        step_q.put({"type": "agent_status", "agent": "planner", "status": "active"})
        try:
            plan_resp = oai.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是一位協助健康管理師（Certified Health Manager）的「健康策略規劃師」。"
                            "使用者是台灣的健康管理師或照護人員，需要為個案、家屬、或臨床工作查詢可信的健康資訊。"
                            "請根據使用者需求，擬定一份 2-4 步的查詢策略：\n"
                            "1. 優先指向權威來源（衛福部、國健署、健保署、各醫學會、疾管署、WHO、PubMed）\n"
                            "2. 指明應擷取的關鍵資訊（適用對象、申請條件、劑量/頻率、警訊徵兆等）\n"
                            "3. 避免使用部落格或商業廣告頁面\n"
                            "請用繁體中文簡潔回答，條列呈現。"
                        ),
                    },
                    {"role": "user", "content": f"健康管理師的查詢需求：{task}"},
                ],
                max_completion_tokens=4000,
            )
            plan_text = (plan_resp.choices[0].message.content or "").strip()
            if not plan_text:
                finish_reason = getattr(plan_resp.choices[0], "finish_reason", "?")
                plan_text = f"(Planner 回傳空內容，finish_reason={finish_reason}。可能是 reasoning tokens 耗盡上限，請調高 max_completion_tokens 或換非 reasoning 模型如 gpt-4o。)"
        except Exception as e:
            plan_text = f"(Planner error: {e})"

        step_q.put({"type": "plan", "text": plan_text})
        step_q.put({"type": "agent_status", "agent": "planner", "status": "done"})

        # ── 2. Browser Agent ─────────────────────────────────────────────
        step_q.put({"type": "agent_status", "agent": "browser", "status": "active"})

        # headless=True: Chrome 跑在背景，使用者透過右下 miniplayer 的 live
        # screenshot 串流看畫面，不會彈出外部視窗。
        browser = Browser("chromium", headless=True)
        llm = ChatOpenAI(model=model, api_key=OPENAI_API_KEY)
        agent = Agent(task=task, llm=llm, browser=browser)
        await browser.start()

        stop_event = asyncio.Event()

        async def _live_capture():
            """Live frame stream from browser-use's agent tab.

            Uses Browser._screenshot(timeout) — browser-use 1.0.6's own helper that
            returns JPEG bytes directly from the daemon. More reliable than hand-
            rolling CDP Target.attach/Page.captureScreenshot. ~4 FPS. No disk writes.
            """
            import base64 as _b64
            import json as _json
            shot_n = 0
            cached_url = ""
            cached_title = ""
            loop = asyncio.get_event_loop()

            while not stop_event.is_set():
                try:
                    # _screenshot is sync; run in executor to not stall the event loop
                    jpeg = await loop.run_in_executor(
                        None, lambda: browser._screenshot(timeout=2.0)
                    )
                    if jpeg:
                        shot_n += 1
                        # Refresh URL/title every 4 frames via CDP Runtime.evaluate
                        if shot_n % 4 == 1:
                            try:
                                cdp = browser._cdp()
                                r = cdp(
                                    'Runtime.evaluate',
                                    expression='JSON.stringify([location.href, document.title])',
                                    returnByValue=True,
                                )
                                pair = _json.loads(r['result']['result']['value'])
                                cached_url, cached_title = pair[0], pair[1]
                            except Exception:
                                pass
                        step_q.put({
                            "type": "screenshot",
                            "data": _b64.b64encode(jpeg).decode('ascii'),
                            "url": cached_url,
                            "title": cached_title,
                            "num": shot_n,
                        })
                except Exception:
                    pass
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.25)
                except asyncio.TimeoutError:
                    pass

        async def _heartbeat():
            tick = 0
            while not stop_event.is_set():
                tick += 1
                step_q.put({"type": "heartbeat", "tick": tick})
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=1.5)
                except asyncio.TimeoutError:
                    pass

        hb_task = asyncio.create_task(_heartbeat())
        cap_task = asyncio.create_task(_live_capture())

        raw_result = ""
        n_steps = 0
        duration = 0.0
        try:
            history = await agent.run(max_steps=max_steps)
            def _call(obj, name, default):
                v = getattr(obj, name, default)
                try: return v() if callable(v) else v
                except Exception: return default
            raw_result = _call(history, "final_result", "") or ""
            n_steps = _call(history, "number_of_steps", 0) or 0
            duration = _call(history, "total_duration_seconds", 0) or 0
            step_q.put({
                "type": "run_stats",
                "n_steps": int(n_steps),
                "duration": round(float(duration), 1),
                "success": _call(history, "is_successful", None),
            })
        except Exception as e:
            stop_event.set()
            step_q.put({"type": "error", "text": f"{type(e).__name__}: {e}"})
            try: await browser.stop()
            except Exception: pass
            return
        finally:
            stop_event.set()
            for tsk in (hb_task, cap_task):
                try: tsk.cancel()
                except Exception: pass

        try:
            await browser.stop()
        except Exception:
            pass

        step_q.put({"type": "agent_status", "agent": "browser", "status": "done"})

        # ── 3. Analyst ───────────────────────────────────────────────────
        step_q.put({"type": "agent_status", "agent": "analyst", "status": "active"})
        context = raw_result or "(no data collected)"
        try:
            syn_resp = oai.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是一位協助健康管理師的「健康資訊分析師」，具備臨床知識與衛教經驗。"
                            "請將 AI 代理蒐集到的原始網路資料，整理成給台灣健康管理師使用的專業報告，格式如下：\n\n"
                            "**📌 重點摘要**（3-5 點，條列）\n"
                            "**📖 詳細說明**（簡要解釋適用對象、條件、流程）\n"
                            "**🏥 資料來源**（條列主要引用來源，如衛福部、國健署、健保署等）\n"
                            "**⚠️ 使用提醒**（若涉及醫療行為，提醒應諮詢醫師；若為長照/補助，提醒核對最新公告）\n\n"
                            "一律使用繁體中文與台灣用語（例如「長期照顧」而非「长期护理」）。"
                            "若原始資料不足以回答，誠實說明並建議補充的查詢方向。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"健康管理師的原始需求：{task}\n\n代理蒐集到的瀏覽資料：\n{context}",
                    },
                ],
                max_completion_tokens=8000,
            )
            synthesis = (syn_resp.choices[0].message.content or "").strip()
            if not synthesis:
                finish_reason = getattr(syn_resp.choices[0], "finish_reason", "?")
                synthesis = (
                    f"(Analyst 回傳空內容，finish_reason={finish_reason}。"
                    f"可能是 reasoning tokens 耗盡 max_completion_tokens 上限；"
                    f"請調高或換非 reasoning 模型如 gpt-4o。)\n\n"
                    f"原始瀏覽結果：\n{raw_result}"
                )
        except Exception as e:
            synthesis = f"(Analyst error: {e})\n\nRaw result:\n{raw_result}"

        step_q.put({"type": "agent_status", "agent": "analyst", "status": "done"})
        step_q.put({"type": "done", "result": synthesis, "raw": raw_result})

    asyncio.run(_run())


# ── sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🩺 HealthAgent")
    st.caption("健康管理 AI 研究助手")
    st.markdown("---")
    _new_alerts = count_new_alerts()
    alert_label = f"🚨 預警通知 ({_new_alerts})" if _new_alerts else "🚨 預警通知"
    page = st.radio(
        "頁面",
        options=[
            "🔍 研究查詢",
            "👤 病患管理",
            "💬 聊天記錄",
            alert_label,
            "🧠 Agent 活動",
            "🤖 值班助手",
            "📊 交班簡報",
        ],
        index=0,
        label_visibility="collapsed",
    )
    if _new_alerts:
        st.error(f"⚠️ 有 {_new_alerts} 筆待處理預警")
    st.markdown("---")
    st.markdown("### ⚙️ 系統設定")
    MODEL_OPTIONS = [
        "gpt-6.3-astra-healthcare",
        "gpt-6.2-astra-healthcare",
        "gpt-6.2-sol-healthcare",
        "gpt-6.1-terra-healthcare",
        "gpt-6.1-sol-healthcare",
        "gpt-6-astra-healthcare",
        "gpt-6-luna-healthcare",
        "gpt-6.3-astra",
        "gpt-6.2-astra",
        "gpt-6.2-sol",
        "gpt-6.1-sol",
        "gpt-6-astra",
        "gpt-6-sol",
        "gpt-6-luna",
        "gpt-5.5-pro",
        "gpt-5.5",
        "gpt-5.4-pro",
        "gpt-5.4",
        "gpt-5.2-pro",
        "gpt-5.2",
        "gpt-5.1",
        "gpt-4.1",
        "gpt-4.1-mini",
        "gpt-4o",
        "gpt-4o-mini",
    ]
    model = st.selectbox(
        "AI 模型",
        options=MODEL_OPTIONS,
        index=0,
        help="預設 gpt-6.3-astra-healthcare（最新健康照護專用）。往下是通用 gpt-6 / gpt-5 / gpt-4 系列。",
    )
    max_steps = st.slider("最大查詢步數", 5, 40, 20, help="限制瀏覽器代理可執行的最大步數")
    st.markdown("---")
    st.markdown("### 💡 常用查詢範例")
    st.markdown("""
- 長期照顧 2.0 申請流程與補助
- 失智症照護資源與機構
- 衛福部最新健康飲食指南
- 慢性病追蹤照護建議
- 預防接種時程與公費對象
- 國健署癌症篩檢對象
""")
    st.markdown("---")
    st.markdown("### 👥 代理團隊")
    st.markdown("""
🎯 **健康策略規劃師**
解析需求、擬定查詢方向

🌐 **醫療資源探勘員**
操控無頭瀏覽器搜尋資料

📋 **健康資訊分析師**
彙整證據、產出專業報告
""")
    st.markdown("---")
    if OPENAI_API_KEY:
        st.success("✅ API Key 已載入")
    else:
        st.error("⚠️ OPENAI_API_KEY 未設定")


# ── page router ───────────────────────────────────────────────────────────────
if page == "👤 病患管理":
    render_patient_page()
    st.stop()

if page == "💬 聊天記錄":
    render_chat_page()
    st.stop()

if page.startswith("🚨"):
    render_alert_page()
    st.stop()

if page == "🧠 Agent 活動":
    render_agent_activity_page()
    st.stop()

if page == "🤖 值班助手":
    render_staff_chat_page()
    st.stop()

if page == "📊 交班簡報":
    render_brief_page()
    st.stop()

# ── hero ──────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="hero">
  <div class="badge"><span class="badge-dot"></span>HEALTH MANAGEMENT · CLINICAL RESEARCH · AI MULTI-AGENT</div>
  <h1>健康管理 AI 助手</h1>
  <p>為健康管理師、照護人員設計的智慧研究工具。三位 AI 代理協同運作：擬定查詢策略、搜尋權威醫療資源、彙整專業健康報告，全程背景執行不干擾您的工作。</p>
</div>
<div class="disclaimer">
  <strong>⚠️ 使用聲明</strong>&nbsp;&nbsp;本系統為資訊彙整工具，提供之內容不構成醫療診斷、治療或處方建議。重要臨床決策請諮詢執業醫師。
</div>
""", unsafe_allow_html=True)

# ── API key guard ─────────────────────────────────────────────────────────────
if not OPENAI_API_KEY:
    st.error("""
### 🔑 請先設定 `OPENAI_API_KEY`

**方法一：終端機（本次 session 有效）**
```powershell
# Windows PowerShell
$env:OPENAI_API_KEY = "sk-proj-..."

# Windows CMD
set OPENAI_API_KEY=sk-proj-...
```
設定後重新執行：
```
streamlit run app.py
```

**方法二：`.env` 檔（永久）**
在 `browser-agent-test/` 建立 `.env`：
```
OPENAI_API_KEY=sk-proj-...
```
""")
    st.stop()

# ── agent status cards ────────────────────────────────────────────────────────
agent_status_ph = st.empty()


def render_agent_cards(statuses: dict):
    agents = [
        ("planner", "🎯", "健康策略規劃師", "解析需求 · 擬定查詢方向"),
        ("browser", "🌐", "醫療資源探勘員", "操控瀏覽器 · 搜尋權威資料"),
        ("analyst", "📋", "健康資訊分析師", "彙整證據 · 產出專業報告"),
    ]
    html = '<div class="agent-grid">'
    for key, icon, name, desc in agents:
        s = statuses.get(key, "waiting")
        cls = {"active": "active", "done": "done", "waiting": "waiting"}.get(s, "waiting")
        label = {"active": "執行中", "done": "已完成", "waiting": "待命"}.get(s, "待命")
        html += f"""
        <div class="agent-card {key} {cls}">
          <div class="agent-icon-wrap">{icon}</div>
          <div class="name">{name}</div>
          <div class="desc">{desc}</div>
          <span class="status-pill {cls}"><span class="status-dot"></span>{label}</span>
        </div>"""
    html += "</div>"
    agent_status_ph.markdown(html, unsafe_allow_html=True)


render_agent_cards({})

# ── task input ────────────────────────────────────────────────────────────────
st.markdown('<div class="input-label">🔍 您想研究什麼健康管理議題？</div>', unsafe_allow_html=True)
st.markdown('<div class="input-hint">描述您想了解的健康議題、照護資源、醫療政策或衛教內容，AI 代理團隊會為您搜尋並彙整專業報告。</div>', unsafe_allow_html=True)
col_input, col_btn = st.columns([5, 1])
with col_input:
    task_input = st.text_area(
        "健康研究任務",
        placeholder="例如：查詢最新「長期照顧2.0」的服務申請流程與補助項目，並整理成給家屬的說明摘要",
        height=120,
        label_visibility="collapsed",
    )
with col_btn:
    st.markdown("<br>", unsafe_allow_html=True)
    run_btn = st.button("🚀 啟動研究", width="stretch")

# ── execution ─────────────────────────────────────────────────────────────────
if run_btn and task_input.strip():
    task = task_input.strip()
    agent_statuses: dict = {}
    tick = 0
    n_steps = 0
    duration = 0.0
    final_done = False

    chrome_ph = st.empty()
    image_ph = st.empty()
    footer_ph = st.empty()
    plan_ph = st.empty()
    result_ph = st.empty()
    error_ph = st.empty()
    mini_ph = st.empty()   # floating YouTube-style live mini-player (position: fixed)

    step_q: stdlib_queue.Queue = stdlib_queue.Queue()
    t = threading.Thread(
        target=run_agent_in_thread,
        args=(task, step_q, model, max_steps),
        daemon=True,
    )
    t.start()

    STAGE_INFO = {
        "planner": ("🎯", "健康策略規劃師", "正在解析您的需求並擬定查詢方向…"),
        "browser": ("🌐", "醫療資源探勘員", "AI 正在無頭瀏覽器中搜尋權威資料（衛福部、健保署、醫學會等）…"),
        "analyst": ("📋", "健康資訊分析師", "正在彙整所有證據，撰寫專業健康報告…"),
    }

    live = {"img_b64": None, "img_bytes": None, "url": "", "title": "", "shot_num": 0}

    def render_mini_player(done_state: bool = False):
        """Floating YouTube-style miniplayer in bottom-right. Shows live JPEG frames."""
        if live["img_b64"]:
            body = f'<img src="data:image/jpeg;base64,{live["img_b64"]}" alt="live"/>'
        else:
            body = (
                '<div class="mp-placeholder">'
                '🌐 等待瀏覽器啟動<span class="dots"></span><br>'
                '<span style="font-size:.68rem;color:#475569;">正在初始化 Chromium…</span>'
                '</div>'
            )
        badge_cls = "done" if done_state else ""
        badge_txt = "COMPLETED" if done_state else "LIVE"
        url_display = live["url"] or "about:blank"
        title_display = live["title"] or "AI 瀏覽器 · 背景執行"
        # Click anywhere on the player to toggle expand; the button is just a
        # visual affordance. Inline onclick is used because Streamlit allows it
        # inside unsafe_allow_html markdown blocks.
        html = (
            '<div class="mini-player" '
            'onclick="this.classList.toggle(&quot;mp-expanded&quot;)">'
              '<div class="mp-head">'
                f'<div class="mp-live {badge_cls}"><div class="mp-live-dot"></div>{badge_txt}</div>'
                f'<div class="mp-url" title="{url_display}">{title_display or url_display}</div>'
                '<button class="mp-expand-btn" '
                'onclick="event.stopPropagation();'
                'this.closest(&quot;.mini-player&quot;).classList.toggle(&quot;mp-expanded&quot;)">'
                '⤢ 放大</button>'
              '</div>'
              f'<div class="mp-body">{body}</div>'
              '<div class="mp-foot">'
                f'<span>幀 <span class="v">#{live["shot_num"]}</span></span>'
                f'<span>模型 <span class="v">{model}</span></span>'
              '</div>'
            '</div>'
        )
        mini_ph.markdown(html, unsafe_allow_html=True)

    def render_preview(statuses: dict, tick: int, done_state: bool, n_steps: int = 0, duration: float = 0.0):
        active_key = None
        for k in ("planner", "browser", "analyst"):
            if statuses.get(k) == "active":
                active_key = k; break
        if not active_key and not done_state:
            active_key = "planner"

        if done_state:
            badge_cls, badge_txt = "done", "COMPLETED"
            url_text = f"healthagent://report?steps={n_steps}&duration={duration:.1f}s"
        else:
            badge_cls, badge_txt = "", "LIVE"
            if live["url"]:
                url_text = live["url"]
            else:
                url_text = {"planner": "healthagent://planning",
                            "browser": "初始化無頭瀏覽器…",
                            "analyst": "healthagent://synthesis"}.get(active_key, "")

        pips = "".join(
            f'<div class="bp-step-pip {({"active":"active","done":"done"}.get(statuses.get(k,"waiting"),""))}"></div>'
            for k in ("planner", "browser", "analyst")
        )

        # ── 1) Top chrome bar ─────────────────────────────────
        chrome_html = (
            '<div class="browser-preview no-bottom">'
              '<div class="bp-chrome">'
                '<div class="bp-dots"><div class="bp-dot red"></div><div class="bp-dot yellow"></div><div class="bp-dot green"></div></div>'
                f'<div class="bp-urlbar"><span class="bp-urlbar-icon">🔒</span><span class="bp-urlbar-text">{url_text}</span></div>'
                f'<div class="bp-live-badge {badge_cls}"><div class="bp-live-dot"></div>{badge_txt}</div>'
              '</div>'
            '</div>'
        )
        chrome_ph.markdown(chrome_html, unsafe_allow_html=True)

        # ── 2) Center viewport: real image OR stage placeholder ─
        if live["img_bytes"] is not None:
            image_ph.image(live["img_bytes"], width="stretch")
        else:
            if done_state:
                icon, title, sub, icon_cls = "✅", "研究完成", "三位 AI 代理已協同完成本次任務", "done"
            else:
                icon, title, sub = STAGE_INFO[active_key]
                icon_cls = ""
            placeholder = (
                '<div class="bp-stage-only">'
                  '<div class="bp-stage-current">'
                    f'<div class="bp-stage-icon-big {icon_cls}">{icon}</div>'
                    f'<div class="bp-stage-title">{title}</div>'
                    f'<div class="bp-stage-sub">{sub}</div>'
                    f'<div class="bp-progress">{pips}</div>'
                  '</div>'
                '</div>'
            )
            image_ph.markdown(placeholder, unsafe_allow_html=True)

        # ── 3) Bottom footer ───────────────────────────────────
        footer_inner = (
            f'<span class="bp-footer-stat">⏱️ 耗時 <span class="bp-footer-val">{duration:.1f}s</span></span>'
            f'<span class="bp-footer-stat">🔢 步數 <span class="bp-footer-val">{n_steps}</span></span>'
            f'<span class="bp-footer-stat">📸 幀數 <span class="bp-footer-val">{live["shot_num"]}</span></span>'
        ) if done_state else (
            f'<span class="bp-footer-stat">💓 節拍 <span class="bp-footer-val">#{tick}</span></span>'
            f'<span class="bp-footer-stat">🎬 即時幀 <span class="bp-footer-val">#{live["shot_num"]}</span></span>'
            f'<span class="bp-footer-stat">🤖 <span class="bp-footer-val">{model}</span></span>'
        )
        footer_ph.markdown(
            f'<div class="browser-preview no-top"><div class="bp-footer">{footer_inner}</div></div>',
            unsafe_allow_html=True,
        )

    # Initial preview + floating mini-player
    render_preview({}, 0, False)
    render_mini_player(False)

    done = False
    spinner_ph = st.empty()
    with spinner_ph:
        with st.spinner("AI 代理團隊研究中…"):
            while not done:
                try:
                    msg = step_q.get(timeout=0.3)
                except stdlib_queue.Empty:
                    if not t.is_alive():
                        done = True
                    continue

                mtype = msg.get("type")

                if mtype == "agent_status":
                    agent_statuses[msg["agent"]] = msg["status"]
                    render_agent_cards(agent_statuses)
                    render_preview(agent_statuses, tick, False)

                elif mtype == "heartbeat":
                    tick = msg["tick"]
                    render_preview(agent_statuses, tick, False)
                    render_mini_player(False)

                elif mtype == "screenshot":
                    import base64 as _b64
                    live["img_b64"] = msg["data"]
                    try:
                        live["img_bytes"] = _b64.b64decode(msg["data"])
                    except Exception:
                        live["img_bytes"] = None
                    live["url"] = msg["url"]
                    live["title"] = msg["title"]
                    live["shot_num"] = msg["num"]
                    render_preview(agent_statuses, tick, False)
                    render_mini_player(False)

                elif mtype == "plan":
                    plan_ph.markdown(
                        f'<div class="plan-box">'
                        f'<div class="plan-box-header">🎯 健康策略規劃師 · 查詢策略</div>'
                        f'<div class="plan-box-body">{msg["text"]}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                elif mtype == "run_stats":
                    n_steps = msg.get("n_steps", 0)
                    duration = msg.get("duration", 0.0)

                elif mtype == "error":
                    error_ph.error(f"❌ 執行錯誤：{msg['text']}")
                    done = True

                elif mtype == "done":
                    done = True
                    final_done = True
                    result_safe = msg["result"].replace("\n", "<br>")
                    result_ph.markdown(
                        f'<div class="result-box">'
                        f'<h3>📋 健康資訊分析師 · 專業報告</h3>'
                        f'<div class="result-box-body">{result_safe}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

    spinner_ph.empty()
    # Final float panel with stats
    render_preview(agent_statuses, tick, final_done, n_steps, duration)
    render_mini_player(final_done)

elif run_btn:
    st.warning("請先輸入目標！")
