"""LINE Messaging API webhook server for HealthAgent.

Runs on its own process (port 8502), parallel to Streamlit (port 8501).
LINE console points to  https://<ngrok-host>/callback

Flow:
  1. Patient scans OA QR → LINE fires `follow` event
       → we reply with welcome + binding instructions.
  2. Patient types  "P0001/1234/1958-03-15"
       → LINE fires `message` event (text)
       → unbound sender → attempt binding (parse + verify against Patient)
       → bound sender   → placeholder chat echo (AI chat comes later)
  3. Signature verification uses LINE_CHANNEL_SECRET (HMAC-SHA256).

Run:
    .venv/Scripts/python.exe webhook.py
or:
    .venv/Scripts/python.exe -m uvicorn webhook:app --host 0.0.0.0 --port 8502 --reload
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from datetime import date, datetime, timedelta

from dotenv import load_dotenv

load_dotenv()

import json  # noqa: E402

from fastapi import FastAPI, Header, HTTPException, Request  # noqa: E402
from linebot.v3 import WebhookParser  # noqa: E402
from linebot.v3.exceptions import InvalidSignatureError  # noqa: E402
from linebot.v3.messaging import (  # noqa: E402
    ApiClient,
    Configuration,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import (  # noqa: E402
    FollowEvent,
    MessageEvent,
    TextMessageContent,
)
from openai import OpenAI  # noqa: E402

from agent_tools import dispatch  # type: ignore  # noqa: E402

from db import (  # noqa: E402
    AgentAction,
    Alert,
    Conversation,
    LineBinding,
    Message,
    Patient,
    audit,
    engine,
    session_scope,
)

# ─── logger ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("webhook")

# ─── config ─────────────────────────────────────────────────────────────────
LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
LINE_CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET", "").strip()

if not LINE_CHANNEL_ACCESS_TOKEN or not LINE_CHANNEL_SECRET:
    log.warning(
        "LINE_CHANNEL_ACCESS_TOKEN / LINE_CHANNEL_SECRET 未設定 — webhook 收到事件也會 500。"
        "請先到 .env 填入兩個值再重啟。"
    )

parser = WebhookParser(LINE_CHANNEL_SECRET or "placeholder")
line_config = Configuration(access_token=LINE_CHANNEL_ACCESS_TOKEN or "placeholder")

# ─── OpenAI (AI health chat) ────────────────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
CHAT_MODEL = (os.getenv("CHAT_MODEL", "").strip() or "gpt-6.3-astra-healthcare")
# Classifier: a fast, JSON-mode-capable model. Override via .env.
ALERT_MODEL = (os.getenv("ALERT_MODEL", "").strip() or "gpt-6-luna")
MAX_HISTORY_MSGS = 10          # how many past turns to include in context
MAX_REPLY_TOKENS = 4000        # OpenAI max_completion_tokens budget
LINE_MAX_CHARS = 4900          # LINE TextMessage hard limit is 5000, keep headroom

_oai_client: OpenAI | None = None


def _get_oai() -> OpenAI | None:
    global _oai_client
    if not OPENAI_API_KEY:
        return None
    if _oai_client is None:
        _oai_client = OpenAI(api_key=OPENAI_API_KEY)
    return _oai_client


CHAT_SYSTEM_PROMPT = (
    "你是 HealthAgent 健康管理助手，正在透過 LINE 與已綁定身分的病患對話。\n"
    "病患資料：姓名 {name}，出生 {dob}。\n\n"
    "準則：\n"
    "1. 一律使用繁體中文與台灣用語。\n"
    "2. 你是健康照護資訊提供者，不是醫師：不下臨床診斷、不開處方、不建議具體劑量。\n"
    "3. 若病患描述緊急或嚴重症狀（胸痛、呼吸困難、意識不清、大量出血等），"
    "請立即建議就醫或撥打 119。\n"
    "4. 一般健康問題給出衛教資訊、生活型態建議、以及何時應就醫的指引。\n"
    "5. 回覆保持親切、口語化。LINE 訊息請控制在 300 字以內，避免冗長條列。\n"
    "6. 若問題超出健康範疇（政治、娛樂等），禮貌婉拒並引導回健康話題。"
)

# ─── staff LINE — regex reminder parser + plain AI chat ─────────────────────
# gpt-6.3-astra-healthcare doesn't support function tools in /v1/chat/completions.
# Reminders are parsed locally with regex; non-reminder messages use the model
# as a plain chat assistant (no tools, no 400 error).

_TIME_QUAL = r'(?:凌晨|早上|上午|下午|晚上|今天|明天)?\s*'
_REM_RE = re.compile(
    # 提醒我 [qualifier] HH:MM [task]
    r'提醒我\s*' + _TIME_QUAL + r'(\d{1,2})[：:點時](\d{0,2})(?:分)?\s*(.*?)\s*$|'
    # [qualifier] HH:MM 提醒我 [task]
    r'' + _TIME_QUAL + r'(\d{1,2})[：:點時](\d{0,2})(?:分)?\s*(?:提醒我|記得)\s*(.*?)\s*$',
    re.MULTILINE,
)

STAFF_LINE_SYSTEM_PROMPT = (
    "你是值班人員的 LINE 提醒助手。\n"
    "【重要】：你有能力設定定時提醒，到時間系統會自動用 LINE 推播給你。\n"
    "- 若訊息含有時間（例如「提醒我23:55吃藥」），系統已自動設定，你只需確認。\n"
    "- 若說「提醒我做某事」但沒說時間，請回覆：「請問幾點要提醒？例如輸入：提醒我23:55吃藥」\n"
    "- 絕對不要說『我沒辦法設定提醒』或建議對方自己設手機鬧鐘。\n"
    "現在時間：{now}\n"
    "回覆用繁體中文，簡潔。"
)


def _parse_line_reminder(text: str) -> dict | None:
    """Return create_self_reminder args if text is a reminder request, else None."""
    m = _REM_RE.search(text)
    if not m:
        return None
    if m.group(1) is not None:      # 提醒我 HH:MM task
        h_s, mi_s, task = m.group(1), m.group(2), m.group(3)
    else:                           # HH:MM 提醒我 task
        h_s, mi_s, task = m.group(4), m.group(5), m.group(6)
    try:
        h, mi = int(h_s), int(mi_s) if mi_s else 0
        if not (0 <= h <= 23 and 0 <= mi <= 59):
            return None
    except (ValueError, TypeError):
        return None
    task = (task or "").strip() or "提醒"
    when = datetime.now().replace(hour=h, minute=mi, second=0, microsecond=0)
    if when < datetime.now():
        when += timedelta(days=1)
    return {"title": task[:200], "scheduled_at": when.isoformat()}


def staff_line_reply(text: str) -> str:
    """Handle staff user's LINE messages: reminders via regex, rest via plain AI."""
    # 1. Try regex reminder parsing — no OpenAI call needed.
    reminder_args = _parse_line_reminder(text)
    if reminder_args:
        result = dispatch("create_self_reminder", reminder_args)
        if result.get("ok"):
            log.info("staff_line reminder set: %s", result)
            return (
                f"✅ 提醒已設定\n"
                f"時間：{reminder_args['scheduled_at'][11:16]}\n"
                f"內容：{reminder_args['title']}"
            )
        return f"⚠️ 設定提醒失敗：{result.get('error', '未知錯誤')}"

    # 2. General chat — no function tools to avoid 400 with reasoning model.
    oai = _get_oai()
    if not oai:
        return "⚠️ OPENAI_API_KEY 未設定。"
    try:
        resp = oai.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": STAFF_LINE_SYSTEM_PROMPT.format(
                        now=datetime.now().strftime("%Y-%m-%d %H:%M")
                    ),
                },
                {"role": "user", "content": text},
            ],
            max_completion_tokens=600,
        )
        return (resp.choices[0].message.content or "").strip() or "(無回應)"
    except Exception as e:
        log.exception("staff_line_reply OpenAI error")
        return f"⚠️ AI 錯誤：{type(e).__name__}: {e}"


# ─── messages (edit here to tweak tone) ─────────────────────────────────────
WELCOME_MSG = (
    "🩺 歡迎加入 HealthAgent 健康管理官方帳號！\n\n"
    "請完成綁定，才能收到個人提醒與使用 AI 諮詢。\n\n"
    "📝 綁定格式（一行送出，用 / 分隔）：\n"
    "    病號/身分證後4碼/生日\n\n"
    "📌 範例：\n"
    "    P0001/1234/1958-03-15\n\n"
    "生日格式為 YYYY-MM-DD。\n"
    "若有疑問請洽您的照護人員。"
)

ALREADY_BOUND_MSG = (
    "✅ 您已完成綁定（患者：{name}）。\n\n"
    "之後可以直接在這裡詢問健康照護相關問題，"
    "或等候我們推送提醒事項。"
)

BIND_FORMAT_HINT = (
    "⚠️ 綁定格式不對。\n\n"
    "請用一行送出，格式：\n"
    "    病號/身分證後4碼/生日\n\n"
    "範例：P0001/1234/1958-03-15"
)

BIND_FAIL_MSG = (
    "❌ 綁定失敗 — {reason}\n\n"
    "請確認資料後重新輸入，或洽您的照護人員。"
)

BIND_SUCCESS_MSG = (
    "✅ 綁定成功！\n\n"
    "歡迎 {name}（病號 {patient_no}）。\n\n"
    "現在起您會收到我們推送的個人提醒，"
    "也可以直接在這裡詢問健康相關問題。\n\n"
    "輸入「幫助」查看指令列表。"
)

# ─── magic keywords ─────────────────────────────────────────────────────────
LOGIN_KEYWORDS = {
    "登入", "登入賬號", "登入帳號", "登錄",
    "綁定", "我要綁定", "重新綁定",
    "login", "signin", "bind",
}
STATUS_KEYWORDS = {"我的資料", "狀態", "我是誰", "whoami", "status"}
UNBIND_KEYWORDS = {"解除綁定", "解綁", "取消綁定", "unbind", "unlink"}
HELP_KEYWORDS = {"幫助", "help", "說明", "選單", "menu", "?", "？"}

ENTER_BIND_MODE_MSG = (
    "🔐 進入登入模式\n\n"
    "請輸入以下格式（一行送出，用 / 分隔）：\n"
    "    病號/身分證後4碼/生日\n\n"
    "📌 範例：\n"
    "    P0001/1234/1958-03-15\n\n"
    "生日格式：YYYY-MM-DD"
)

UNBOUND_HINT_MSG = (
    "👋 您好！您尚未綁定病患身分。\n\n"
    "📝 請輸入「登入賬號」開始綁定流程。\n"
    "輸入「幫助」查看說明。"
)

HELP_MSG_UNBOUND = (
    "📖 指令說明（未綁定）\n\n"
    "・「登入賬號」/「綁定」→ 開始綁定病患身分\n"
    "・「幫助」→ 顯示此說明\n\n"
    "完成綁定後才能使用 AI 諮詢與接收提醒。"
)

HELP_MSG_BOUND = (
    "📖 指令說明\n\n"
    "・「狀態」→ 查看目前綁定資訊\n"
    "・「解除綁定」→ 解除現有綁定\n"
    "・「登入賬號」→ 重新綁定（需先解綁）\n"
    "・「幫助」→ 顯示此說明\n"
    "・其他任意文字 → AI 健康諮詢"
)

STATUS_MSG = (
    "📊 您的綁定狀態\n\n"
    "姓名：{name}\n"
    "病號：{patient_no}\n"
    "綁定時間：{bound_at}"
)

UNBIND_SUCCESS_MSG = (
    "🔓 已解除綁定。\n\n"
    "輸入「登入賬號」可重新綁定其他病患身分。"
)

REBIND_BLOCKED_MSG = (
    "⚠️ 您已綁定為：{name}\n\n"
    "若要重新綁定，請先輸入「解除綁定」，再輸入「登入賬號」。"
)

# ─── binding parser ─────────────────────────────────────────────────────────
# Accept several separators: / | 、 or whitespace
BINDING_RE = re.compile(
    r"^\s*([A-Za-z0-9]{2,20})[\s/|、,]+(\d{4})[\s/|、,]+(\d{4})-?(\d{2})-?(\d{2})\s*$"
)


def parse_binding(text: str) -> tuple[str, str, date] | None:
    """Parse 'P0001/1234/1958-03-15' → (patient_no, id_last4, dob) or None."""
    m = BINDING_RE.match(text.strip())
    if not m:
        return None
    patient_no, id4, y, mo, d = m.groups()
    try:
        dob = date(int(y), int(mo), int(d))
    except ValueError:
        return None
    return patient_no, id4, dob


# ─── LINE reply helper ──────────────────────────────────────────────────────
def reply(reply_token: str, text: str) -> None:
    """Call LINE Reply API. Logs on failure, never raises."""
    if not LINE_CHANNEL_ACCESS_TOKEN:
        log.error("reply skipped: LINE_CHANNEL_ACCESS_TOKEN 未設定")
        return
    try:
        with ApiClient(line_config) as client:
            api = MessagingApi(client)
            api.reply_message(
                ReplyMessageRequest(
                    reply_token=reply_token,
                    messages=[TextMessage(text=text)],
                )
            )
    except Exception as e:
        log.exception("reply failed: %s", e)


# ─── DB helpers ─────────────────────────────────────────────────────────────
def find_binding(line_user_id: str) -> tuple[LineBinding, Patient] | None:
    with session_scope() as s:
        b = s.query(LineBinding).filter(LineBinding.line_user_id == line_user_id).first()
        if not b:
            return None
        p = s.get(Patient, b.patient_id)
        if not p:
            return None
        # Detach from session so caller can read fields after context exits
        s.expunge(b)
        s.expunge(p)
        return b, p


def try_bind(line_user_id: str, display_name: str, raw_text: str) -> tuple[bool, str]:
    """Validate binding attempt. Returns (success, user_facing_message)."""
    parsed = parse_binding(raw_text)
    if not parsed:
        return False, BIND_FORMAT_HINT

    patient_no, id4, dob = parsed

    try:
        with session_scope() as s:
            # Collision check: this line_user_id already bound to someone?
            existing = s.query(LineBinding).filter(
                LineBinding.line_user_id == line_user_id
            ).first()
            if existing:
                p_existing = s.get(Patient, existing.patient_id)
                return False, (
                    f"此 LINE 帳號已綁定（病患：{p_existing.name if p_existing else '未知'}）。"
                    "若要重新綁定請洽照護人員。"
                )

            patient = s.query(Patient).filter(
                Patient.patient_no == patient_no,
                Patient.is_active == True,  # noqa: E712
            ).first()
            if not patient:
                return False, BIND_FAIL_MSG.format(reason="查無此病號或已停用")

            if patient.id_last4 != id4:
                audit(
                    "bind_fail_id_mismatch",
                    patient_id=patient.patient_id,
                    actor=line_user_id,
                    payload=f"provided_id_last4={id4}",
                )
                return False, BIND_FAIL_MSG.format(reason="身分證後 4 碼不符")

            if patient.dob != dob:
                audit(
                    "bind_fail_dob_mismatch",
                    patient_id=patient.patient_id,
                    actor=line_user_id,
                    payload=f"provided_dob={dob}",
                )
                return False, BIND_FAIL_MSG.format(reason="生日不符")

            # Another LINE might already be bound to this patient — reject, 1:1
            patient_bound = s.query(LineBinding).filter(
                LineBinding.patient_id == patient.patient_id
            ).first()
            if patient_bound:
                return False, BIND_FAIL_MSG.format(
                    reason=f"病號 {patient_no} 已被其他 LINE 帳號綁定"
                )

            # All checks pass — create binding
            binding = LineBinding(
                patient_id=patient.patient_id,
                line_user_id=line_user_id,
                display_name=display_name or None,
                verified=True,
                bound_at=datetime.now(),
            )
            s.add(binding)
            s.flush()

            audit(
                "bind_success",
                patient_id=patient.patient_id,
                actor=line_user_id,
                payload=f"display_name={display_name}",
            )
            return True, BIND_SUCCESS_MSG.format(
                name=patient.name, patient_no=patient.patient_no
            )
    except Exception as e:
        log.exception("try_bind DB error")
        return False, BIND_FAIL_MSG.format(reason=f"系統錯誤 ({type(e).__name__})")


# ─── AI chat (OpenAI) ──────────────────────────────────────────────────────
def ensure_conversation(patient_id: int) -> int:
    """Return an active conversation_id for this patient (reuse or create)."""
    with session_scope() as s:
        c = (
            s.query(Conversation)
            .filter(Conversation.patient_id == patient_id)
            .order_by(Conversation.conversation_id.desc())
            .first()
        )
        if c:
            return c.conversation_id
        c = Conversation(patient_id=patient_id, title="LINE chat")
        s.add(c)
        s.flush()
        return c.conversation_id


def load_history(conversation_id: int, limit: int = MAX_HISTORY_MSGS) -> list[dict]:
    """Return last N messages in chronological order as OpenAI-formatted dicts."""
    with session_scope() as s:
        rows = (
            s.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .order_by(Message.message_id.desc())
            .limit(limit)
            .all()
        )
    rows = list(reversed(rows))
    return [{"role": r.role, "content": r.content} for r in rows]


def save_message(
    conversation_id: int,
    role: str,
    content: str,
    model: str | None = None,
) -> None:
    with session_scope() as s:
        s.add(Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            model=model,
        ))
        c = s.get(Conversation, conversation_id)
        if c:
            c.last_active_at = datetime.now()


def ai_reply(patient_id: int, patient_name: str, patient_dob: date | None, user_text: str) -> str:
    """Save user msg, call OpenAI, save assistant msg, return reply text."""
    oai = _get_oai()
    if not oai:
        return "⚠️ AI 諮詢暫不可用（伺服器未設定 OPENAI_API_KEY）。"

    conv_id = ensure_conversation(patient_id)
    save_message(conv_id, "user", user_text)
    history = load_history(conv_id, MAX_HISTORY_MSGS)

    dob_str = patient_dob.strftime("%Y-%m-%d") if patient_dob else "未填"
    system_content = CHAT_SYSTEM_PROMPT.format(name=patient_name, dob=dob_str)

    try:
        resp = oai.chat.completions.create(
            model=CHAT_MODEL,
            messages=[{"role": "system", "content": system_content}, *history],
            max_completion_tokens=MAX_REPLY_TOKENS,
        )
        answer = (resp.choices[0].message.content or "").strip()
        if not answer:
            finish_reason = getattr(resp.choices[0], "finish_reason", "?")
            answer = (
                f"⚠️ AI 回覆為空（finish_reason={finish_reason}）。"
                "請試著用不同方式重新表達您的問題。"
            )
    except Exception as e:
        log.exception("ai_reply OpenAI error")
        answer = (
            f"⚠️ 系統暫時無法回覆（{type(e).__name__}）。請稍後再試，"
            "或輸入「幫助」查看指令。"
        )

    if len(answer) > LINE_MAX_CHARS:
        answer = answer[: LINE_MAX_CHARS - 1] + "…"

    save_message(conv_id, "assistant", answer, model=CHAT_MODEL)
    return answer


# ─── AI safety-triage classifier ───────────────────────────────────────────
CLASSIFIER_SYSTEM = (
    "You are a clinical safety triage classifier for a Taiwan health management "
    "chatbot. Analyze the latest patient message (and the bot's reply) and decide "
    "if this exchange should be escalated to a human care worker.\n\n"
    "Respond ONLY with a JSON object, no markdown, no prose:\n"
    '{\n'
    '  "severity": "none" | "info" | "warning" | "urgent",\n'
    '  "category": "emergency_symptom" | "mental_health" | "medication_concern" '
    '| "chronic_worsening" | "fall_injury" | "other" | null,\n'
    '  "summary": "一句話描述關注點（繁體中文，最多 60 字）",\n'
    '  "rationale": "為何評估為此嚴重度（繁體中文，1-3 句）"\n'
    '}\n\n'
    "Severity guide:\n"
    "- urgent: emergency — chest pain, severe breathing difficulty, stroke signs, "
    "suicidal ideation, severe bleeding, loss of consciousness, severe allergic "
    "reaction. Needs immediate human callback.\n"
    "- warning: concerning but not emergency — persistent severe pain, worrying "
    "medication side effects, worsening chronic condition, mental distress, falls. "
    "Care worker should follow up within the day.\n"
    "- info: minor issue worth logging (e.g., appointment question, general query).\n"
    "- none: routine chat, no clinical content.\n\n"
    "Be conservative but not alarmist. If unsure between warning and info, pick info."
)


def _parse_classifier_json(raw: str) -> dict | None:
    import json
    raw = raw.strip()
    # Strip ```json fences if the model ignored instructions
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        log.warning("classifier returned non-JSON: %r", raw[:200])
        return None


def classify_and_alert(
    patient_id: int,
    patient_name: str,
    user_text: str,
    bot_reply: str,
) -> None:
    """Run OpenAI triage on the just-completed turn; write Alert row if ≥ warning.

    Called fire-and-forget from the message handler, so never raises.
    """
    oai = _get_oai()
    if not oai:
        return

    try:
        resp = oai.chat.completions.create(
            model=ALERT_MODEL,
            messages=[
                {"role": "system", "content": CLASSIFIER_SYSTEM},
                {
                    "role": "user",
                    "content": (
                        f"病患：{patient_name}\n\n"
                        f"病患訊息：\n{user_text}\n\n"
                        f"AI 回覆：\n{bot_reply}"
                    ),
                },
            ],
            response_format={"type": "json_object"},
            max_completion_tokens=500,
        )
        raw = resp.choices[0].message.content or ""
    except Exception:
        log.exception("classifier OpenAI error")
        return

    data = _parse_classifier_json(raw)
    if not data:
        return

    severity = (data.get("severity") or "none").lower()
    if severity not in ("warning", "urgent"):
        return  # don't bother storing info/none

    summary = (data.get("summary") or "")[:500]
    rationale = data.get("rationale") or ""
    category = (data.get("category") or "other")[:50]

    alert_id: int | None = None
    try:
        with session_scope() as s:
            # Link to the latest user message for this patient (just saved above).
            last_msg = (
                s.query(Message)
                .join(Conversation, Conversation.conversation_id == Message.conversation_id)
                .filter(
                    Conversation.patient_id == patient_id,
                    Message.role == "user",
                )
                .order_by(Message.message_id.desc())
                .first()
            )
            alert_row = Alert(
                patient_id=patient_id,
                message_id=last_msg.message_id if last_msg else None,
                severity=severity,
                category=category,
                summary=summary,
                rationale=rationale,
                user_text=user_text[:2000],
                status="new",
                model=ALERT_MODEL,
            )
            s.add(alert_row)
            s.flush()
            alert_id = alert_row.alert_id
        log.info(
            "ALERT raised: id=%s patient=%s severity=%s category=%s — %s",
            alert_id, patient_name, severity, category, summary,
        )
    except Exception:
        log.exception("failed to write Alert row")

    # Autopilot: fire the autonomous agent in a thread. Sync (classify_and_alert
    # already runs in a thread via asyncio.to_thread), so plain function call.
    if alert_id is not None:
        try:
            from alert_agent import run_alert_agent
            run_alert_agent(alert_id)
        except Exception:
            log.exception("alert_agent crashed for alert_id=%s", alert_id)


async def _background_classify(
    patient_id: int,
    patient_name: str,
    user_text: str,
    bot_reply: str,
) -> None:
    try:
        await asyncio.to_thread(
            classify_and_alert, patient_id, patient_name, user_text, bot_reply,
        )
    except Exception:
        log.exception("background classify task crashed")


# ─── LINE user display name lookup (optional, best-effort) ─────────────────
def get_display_name(line_user_id: str) -> str:
    if not LINE_CHANNEL_ACCESS_TOKEN:
        return ""
    try:
        with ApiClient(line_config) as client:
            api = MessagingApi(client)
            profile = api.get_profile(line_user_id)
            return profile.display_name or ""
    except Exception as e:
        log.warning("get_profile failed: %s", e)
        return ""


# ─── FastAPI app ────────────────────────────────────────────────────────────
app = FastAPI(title="HealthAgent LINE Webhook")


@app.on_event("startup")
def _ensure_alert_table() -> None:
    """Create Alert + AgentAction tables on first boot (idempotent)."""
    try:
        Alert.__table__.create(bind=engine, checkfirst=True)
    except Exception:
        log.exception("ensure Alert table failed — AI 預警可能無法寫入")
    try:
        AgentAction.__table__.create(bind=engine, checkfirst=True)
    except Exception:
        log.exception("ensure AgentAction table failed — Agent 自動化紀錄無法寫入")


@app.get("/")
def root():
    return {"service": "HealthAgent LINE Webhook", "status": "running"}


@app.get("/health")
def health():
    return {
        "ok": True,
        "token_set": bool(LINE_CHANNEL_ACCESS_TOKEN),
        "secret_set": bool(LINE_CHANNEL_SECRET),
    }


@app.post("/callback")
async def callback(request: Request, x_line_signature: str = Header(None)):
    body_bytes = await request.body()
    body = body_bytes.decode("utf-8")

    if not LINE_CHANNEL_SECRET:
        log.error("callback hit but LINE_CHANNEL_SECRET empty → cannot verify signature")
        raise HTTPException(500, "server missing LINE_CHANNEL_SECRET")

    try:
        events = parser.parse(body, x_line_signature or "")
    except InvalidSignatureError:
        log.warning("invalid signature from %s", request.client.host if request.client else "?")
        raise HTTPException(400, "invalid signature")

    for event in events:
        try:
            await handle_event(event)
        except Exception:
            log.exception("handle_event error")

    return {"ok": True}


# ─── in-memory session state (未綁定使用者是否已進入綁定模式) ───────────
# 重啟 webhook 會清空，是刻意的 — 使用者只要重傳「登入賬號」就能重新進入。
pending_bind: set[str] = set()


def do_unbind(line_user_id: str) -> bool:
    """Delete LineBinding row. Returns True if something was deleted."""
    try:
        with session_scope() as s:
            b = s.query(LineBinding).filter(
                LineBinding.line_user_id == line_user_id
            ).first()
            if not b:
                return False
            patient_id = b.patient_id
            s.delete(b)
        audit("line_unbind", patient_id=patient_id, actor=line_user_id)
        return True
    except Exception:
        log.exception("do_unbind error")
        return False


# ─── event dispatcher ───────────────────────────────────────────────────────
async def handle_event(event):
    source_user_id = getattr(event.source, "user_id", None)
    if not source_user_id:
        return

    if isinstance(event, FollowEvent):
        log.info("follow: %s", source_user_id)
        existing = find_binding(source_user_id)
        if existing:
            _, p = existing
            reply(event.reply_token, ALREADY_BOUND_MSG.format(
                name=p.name, patient_no=p.patient_no,
            ))
        else:
            reply(event.reply_token, WELCOME_MSG)
        audit("line_follow", actor=source_user_id)
        return

    if isinstance(event, MessageEvent) and isinstance(event.message, TextMessageContent):
        text = (event.message.text or "").strip()
        log.info("msg from %s: %r", source_user_id[:10] + "…", text[:50])

        # If this message is from the staff user (LINE_DEFAULT_USER_ID), route to
        # the tool-capable staff agent instead of the patient chat AI.
        staff_line_id = os.getenv("LINE_DEFAULT_USER_ID", "").strip()
        if staff_line_id and source_user_id == staff_line_id:
            answer = await asyncio.to_thread(staff_line_reply, text)
            reply(event.reply_token, answer)
            return

        existing = find_binding(source_user_id)
        is_bound = existing is not None
        lowered = text.lower()

        # ── 0. 幫助 (兩種狀態都可用) ──────────────────────────────
        if text in HELP_KEYWORDS or lowered in HELP_KEYWORDS:
            reply(event.reply_token, HELP_MSG_BOUND if is_bound else HELP_MSG_UNBOUND)
            return

        # ── 1. 已綁定使用者的指令 ────────────────────────────────
        if is_bound:
            _, p = existing

            if text in STATUS_KEYWORDS or lowered in STATUS_KEYWORDS:
                b = existing[0]
                bound_at = b.bound_at.strftime("%Y-%m-%d %H:%M") if b.bound_at else "-"
                reply(event.reply_token, STATUS_MSG.format(
                    name=p.name, patient_no=p.patient_no, bound_at=bound_at,
                ))
                return

            if text in UNBIND_KEYWORDS or lowered in UNBIND_KEYWORDS:
                if do_unbind(source_user_id):
                    pending_bind.discard(source_user_id)
                    reply(event.reply_token, UNBIND_SUCCESS_MSG)
                else:
                    reply(event.reply_token, "⚠️ 解除綁定失敗，請稍後再試。")
                return

            if text in LOGIN_KEYWORDS or lowered in LOGIN_KEYWORDS:
                reply(event.reply_token, REBIND_BLOCKED_MSG.format(name=p.name))
                return

            # 一般訊息 → AI 聊天（off the event loop since OpenAI call is sync）
            audit("chat_message", patient_id=p.patient_id, actor=source_user_id,
                  payload=f"text={text[:200]}")
            answer = await asyncio.to_thread(
                ai_reply, p.patient_id, p.name, p.dob, text,
            )
            reply(event.reply_token, answer)
            # Fire-and-forget safety classifier — doesn't delay patient reply.
            asyncio.create_task(_background_classify(
                p.patient_id, p.name, text, answer,
            ))
            return

        # ── 2. 未綁定使用者 ──────────────────────────────────────
        # 2a. 輸入「登入賬號」→ 進入綁定模式
        if text in LOGIN_KEYWORDS or lowered in LOGIN_KEYWORDS:
            pending_bind.add(source_user_id)
            reply(event.reply_token, ENTER_BIND_MODE_MSG)
            return

        # 2b. 已在綁定模式 → 嘗試解析
        if source_user_id in pending_bind:
            display_name = get_display_name(source_user_id)
            ok, msg = try_bind(source_user_id, display_name, text)
            if ok:
                pending_bind.discard(source_user_id)
            reply(event.reply_token, msg)
            return

        # 2c. 未綁定、未進綁定模式 → 提示
        reply(event.reply_token, UNBOUND_HINT_MSG)
        return

    # Other event types we don't care about right now (join / leave / sticker etc.)
    log.info("unhandled event type: %s", type(event).__name__)


# ─── dev runner ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("WEBHOOK_PORT", "8502"))
    log.info("starting webhook on http://0.0.0.0:%d", port)
    uvicorn.run("webhook:app", host="0.0.0.0", port=port, reload=False)
