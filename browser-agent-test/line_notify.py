"""LINE Messaging API push helper.

All functions are opt-in and safe:
  - If LINE_CHANNEL_ACCESS_TOKEN is not set, every call returns (False, reason)
    without raising. Caller never has to wrap in try/except for config misses.
  - Network / API failures are caught and returned as (False, error_text) too.
  - No side effects on the main agent pipeline.
"""
from __future__ import annotations

import os
from typing import Tuple

import requests

PUSH_URL = "https://api.line.me/v2/bot/message/push"
BROADCAST_URL = "https://api.line.me/v2/bot/message/broadcast"


def _token() -> str:
    return os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()


def _default_user_id() -> str:
    return os.getenv("LINE_DEFAULT_USER_ID", "").strip()


def is_configured() -> bool:
    """True iff an access token is present. User ID checked at send time."""
    return bool(_token())


def status() -> dict:
    """Snapshot for UI display — never raises."""
    return {
        "token_set": bool(_token()),
        "user_id_set": bool(_default_user_id()),
        "user_id_preview": (_default_user_id()[:6] + "…") if _default_user_id() else "",
    }


def push_text(text: str, user_id: str = "", max_chars: int = 4500) -> Tuple[bool, str]:
    """Push one text message. Returns (ok, detail).

    Returns (False, "...") instead of raising on any failure — the caller
    can show the detail in UI but keep running.
    """
    tok = _token()
    if not tok:
        return False, "LINE_CHANNEL_ACCESS_TOKEN 未設定"
    uid = (user_id or _default_user_id()).strip()
    if not uid:
        return False, "LINE_DEFAULT_USER_ID 未設定（或未傳 user_id 參數）"
    body = (text or "").strip()
    if not body:
        return False, "訊息為空"
    if len(body) > max_chars:
        body = body[: max_chars - 1] + "…"
    try:
        r = requests.post(
            PUSH_URL,
            headers={
                "Authorization": f"Bearer {tok}",
                "Content-Type": "application/json",
            },
            json={"to": uid, "messages": [{"type": "text", "text": body}]},
            timeout=10,
        )
    except requests.RequestException as e:
        return False, f"網路錯誤：{type(e).__name__}: {e}"

    if r.status_code == 200:
        return True, "已送出"
    # LINE returns JSON error details in body
    detail = r.text[:200] if r.text else ""
    return False, f"HTTP {r.status_code} — {detail}"


def push_research_report(task: str, summary: str, user_id: str = "") -> Tuple[bool, str]:
    """Format and push an Analyst-style research report."""
    # Trim summary for LINE — 4500 char ceiling, leave headroom for the header
    header = f"🩺 HealthAgent · 研究完成\n\n📋 任務：\n{task}\n\n📑 報告摘要：\n"
    budget = 4500 - len(header) - 20
    body = summary if len(summary) <= budget else summary[: budget - 1] + "…（完整內容請看 app）"
    return push_text(header + body, user_id=user_id)
