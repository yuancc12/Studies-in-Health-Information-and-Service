"""Short-term deterioration signal and contact timing analysis.

analyze_patient(patient_id) → dict
  - signal: "attention" | "normal" | "unknown"
  - level: 0 (normal) | 1 (mild) | 2 (moderate) | 3 (urgent)
  - key_findings: list[str]
  - suggested_action: str
  - last_contact_days: int | None
  - contact_overdue: bool
  - recommended_contact_days: int
  - analyzed_at: str (ISO)
  - error: str | None
"""
from __future__ import annotations
import logging
import os
from datetime import datetime, timezone

log = logging.getLogger("deterioration_service")

_CONTACT_FREQ = {"high": 7, "medium": 14, "low": 30}  # days per risk tier

def analyze_patient(patient_id: int) -> dict:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))

    from db import engine, Message as MessageModel, Patient, session_scope
    from sqlalchemy import text as sql_text
    import json as _json

    now = datetime.now(timezone.utc)
    result = {
        "signal": "unknown",
        "level": 0,
        "key_findings": [],
        "suggested_action": "",
        "last_contact_days": None,
        "contact_overdue": False,
        "recommended_contact_days": 14,
        "analyzed_at": now.isoformat(),
        "error": None,
        "alert_created": False,
    }

    # 1. Fetch last 20 inbound messages (role='user') via Conversation join
    try:
        with session_scope() as s:
            rows = s.execute(sql_text(
                "SELECT TOP 20 m.content, m.role, m.created_at "
                "FROM dbo.Message m "
                "JOIN dbo.Conversation c ON m.conversation_id = c.conversation_id "
                "WHERE c.patient_id = :pid AND m.role = 'user' "
                "ORDER BY m.created_at DESC"
            ), {"pid": patient_id}).fetchall()
        messages = []
        last_msg_time = None
        for r in rows:
            d = dict(r._mapping)
            text = (d.get("content") or "").strip()
            if text:
                messages.append(text)
            if last_msg_time is None and d.get("created_at"):
                last_msg_time = d["created_at"]

        if last_msg_time:
            if hasattr(last_msg_time, "replace"):
                last_msg_time = last_msg_time.replace(tzinfo=timezone.utc) if last_msg_time.tzinfo is None else last_msg_time
            result["last_contact_days"] = (now - last_msg_time).days
    except Exception as e:
        log.warning("fetch messages failed: %s", e)
        messages = []

    # 2. Fetch recent 5 alerts (Alert table: patient_id, severity, summary, rationale)
    try:
        with session_scope() as s:
            alert_rows = s.execute(sql_text(
                "SELECT TOP 5 severity, summary, rationale, status, created_at "
                "FROM dbo.Alert "
                "WHERE patient_id = :pid "
                "ORDER BY created_at DESC"
            ), {"pid": patient_id}).fetchall()
        alerts = [dict(r._mapping) for r in alert_rows]
        for a in alerts:
            if a.get("created_at"):
                a["created_at"] = str(a["created_at"])
    except Exception as e:
        log.warning("fetch alerts failed: %s", e)
        alerts = []

    # 3. Fetch latest risk score
    try:
        with session_scope() as s:
            risk_row = s.execute(sql_text(
                "SELECT TOP 1 risk_score, tier FROM dbo.PatientRiskScore "
                "WHERE patient_id = :pid ORDER BY created_at DESC"
            ), {"pid": patient_id}).first()
        risk_tier = risk_row.tier if risk_row else None
        risk_score = float(risk_row.risk_score) if risk_row else None
    except Exception as e:
        log.warning("fetch risk failed: %s", e)
        risk_tier = None
        risk_score = None

    # 4. Contact timing
    freq = _CONTACT_FREQ.get(risk_tier or "medium", 14)
    result["recommended_contact_days"] = freq
    if result["last_contact_days"] is not None:
        result["contact_overdue"] = result["last_contact_days"] > freq

    # 5. LLM analysis (if messages exist)
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("STAFF_AGENT_MODEL", "gpt-6-luna").strip()

    if not messages:
        result["signal"] = "unknown"
        result["suggested_action"] = "此個案目前無訊息記錄，建議主動聯繫確認狀況。"
        return result

    if not api_key:
        result["error"] = "OPENAI_API_KEY 未設定"
        return result

    msg_text = "\n".join(f"- {m}" for m in messages[:20])
    alert_text = "\n".join(
        f"- [{a.get('severity','?')}] {a.get('summary','')}：{a.get('rationale','')}"
        for a in alerts[:5]
    ) or "（無近期預警）"
    risk_text = f"{(risk_score*100):.1f}%（{risk_tier or '未評估'}）" if risk_score else "尚未評估"

    prompt = (
        "你是臨床健康管理師的 AI 輔助系統。請分析以下病患近期訊息，判斷是否有惡化跡象。\n\n"
        f"目前住院風險評估：{risk_text}\n\n"
        f"近期預警紀錄：\n{alert_text}\n\n"
        f"近期病患訊息（新→舊）：\n{msg_text}\n\n"
        "請輸出合法 JSON（不加其他文字）：\n"
        '{"signal":"attention或normal","level":0到3的整數,'
        '"key_findings":["具體觀察1","觀察2"],'
        '"suggested_action":"給健管師的一句建議行動"}'
        "\nlevel: 0=正常, 1=輕微注意, 2=需主動追蹤, 3=緊急介入"
    )

    try:
        from openai import OpenAI
        oai = OpenAI(api_key=api_key)
        resp = oai.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=400,
            response_format={"type": "json_object"},
        )
        data = _json.loads((resp.choices[0].message.content or "{}").strip())
        result["signal"] = str(data.get("signal", "unknown"))
        result["level"] = int(data.get("level", 0))
        result["key_findings"] = list(data.get("key_findings", []))
        result["suggested_action"] = str(data.get("suggested_action", ""))
    except Exception as e:
        log.exception("LLM deterioration analysis failed")
        result["error"] = f"{type(e).__name__}: {e}"

    # Auto-create Alert if level >= 2
    if result["signal"] == "attention" and result["level"] >= 2:
        try:
            from db import Alert, session_scope
            _sev = "urgent" if result["level"] >= 3 else "warning"
            _summary = f"惡化信號偵測（level {result['level']}）：{result['suggested_action'][:200]}"
            _rationale = "\n".join(result["key_findings"][:5])
            with session_scope() as _s:
                _alert = Alert(
                    patient_id=patient_id,
                    severity=_sev,
                    category="deterioration_signal",
                    summary=_summary,
                    rationale=_rationale,
                    status="new",
                )
                _s.add(_alert)
            result["alert_created"] = True
            log.info("auto-alert created patient_id=%s level=%s", patient_id, result["level"])
        except Exception as _e:
            log.warning("auto-alert creation failed: %s", _e)
            result["alert_created"] = False
    else:
        result["alert_created"] = False

    return result
