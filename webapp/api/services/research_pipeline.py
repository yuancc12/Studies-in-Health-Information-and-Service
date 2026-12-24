"""Research pipeline: Planner → Browser-use → Analyst, streamed over asyncio.Queue.

Wraps the multi-agent flow originally defined in
`browser-agent-test/app.py :: run_agent_in_thread()` but:

  * uses `asyncio.Queue` end-to-end (no stdlib Queue + threads blocking the loop)
  * owns session_ids in-memory so the SSE endpoint can resubscribe
  * emits exactly the event schema the frontend expects
  * rewrites the Planner system prompt to avoid "same sites every time"
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, AsyncIterator

log = logging.getLogger("research_pipeline")

_OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
_DEFAULT_MODEL = os.getenv("RESEARCH_MODEL", "").strip() or "gpt-6-luna"
_DEFAULT_MAX_STEPS = int(os.getenv("RESEARCH_MAX_STEPS", "25"))


# ─── Improved planner prompt ────────────────────────────────────────────────
# Addresses the "same sites every time" problem: lists a broad whitelist of
# categories and explicitly requires the Planner to pick dynamically.
PLANNER_SYSTEM_PROMPT = (
    "你是一位協助健康管理師（Certified Health Manager）的「健康策略規劃師」。"
    "使用者是台灣的健康管理師或照護人員，需要為個案、家屬或臨床工作查詢可信的健康資訊。"
    "請根據使用者需求，擬定一份 2-4 步的查詢策略。\n\n"
    "**可用來源範圍（以健康資訊網站為主，包含但不限於）：**\n"
    "- 政府機關：衛福部、國健署、健保署、疾管署、食藥署、長照 2.0 等\n"
    "- 國際組織：WHO、US CDC、NIH、ECDC、NICE 等\n"
    "- 醫學期刊與資料庫：PubMed、Cochrane、UpToDate、JAMA、NEJM、BMJ\n"
    "- 醫學會與醫院官網：各專科醫學會（如心臟學會、糖尿病學會）、各大醫學中心衛教專區\n"
    "- 經同儕審查的健康入口網站\n\n"
    "**規劃準則：**\n"
    "1. 請依使用者具體問題**動態挑選**最相關的 2-4 個來源，不要每次都用相同組合。\n"
    "   例如：慢性病申請 → 健保署 + 國健署；藥物交互作用 → 食藥署 + UpToDate；"
    "新興傳染病 → 疾管署 + WHO + CDC。\n"
    "2. 指明每一步應擷取的**具體關鍵資訊**（適用對象、申請條件、劑量/頻率、警訊徵兆、"
    "本土流行病學數字等）。\n"
    "3. **避免部落格、個人網站、商業廣告頁面**；若醫院衛教頁面也可，但以官方為優先。\n"
    "4. 用繁體中文、台灣用語，條列呈現，簡潔明確。"
)

ANALYST_SYSTEM_PROMPT = (
    "你是一位協助健康管理師的「健康資訊分析師」，具備臨床知識與衛教經驗。"
    "請將 AI 代理蒐集到的原始網路資料，整理成給台灣健康管理師使用的專業報告，格式如下：\n\n"
    "**📌 重點摘要**（3-5 點，條列）\n"
    "**📖 詳細說明**（簡要解釋適用對象、條件、流程）\n"
    "**🏥 資料來源**（條列主要引用來源，如衛福部、國健署、健保署等）\n"
    "**⚠️ 使用提醒**（若涉及醫療行為，提醒應諮詢醫師；若為長照/補助，提醒核對最新公告）\n\n"
    "一律使用繁體中文與台灣用語（例如「長期照顧」而非「长期护理」）。"
    "若原始資料不足以回答，誠實說明並建議補充的查詢方向。"
)


# ─── session store ──────────────────────────────────────────────────────────
@dataclass
class ResearchSession:
    id: str
    task: str
    model: str
    max_steps: int
    created_at: float = field(default_factory=time.time)
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    done: asyncio.Event = field(default_factory=asyncio.Event)
    task_handle: asyncio.Task | None = None
    # Replay buffer so a late-subscribing SSE client sees everything from the start
    history: list[dict] = field(default_factory=list)


_SESSIONS: dict[str, ResearchSession] = {}


def get_session(sid: str) -> ResearchSession | None:
    return _SESSIONS.get(sid)


# ─── pipeline ───────────────────────────────────────────────────────────────
def start_research(
    task: str,
    model: str | None = None,
    max_steps: int | None = None,
    created_by: int | None = None,
) -> str:
    """Kick off a research run. Returns the session_id."""
    if not task or not task.strip():
        raise ValueError("task must be non-empty")

    sid = uuid.uuid4().hex[:16]
    sess = ResearchSession(
        id=sid,
        task=task.strip(),
        model=(model or _DEFAULT_MODEL).strip(),
        max_steps=int(max_steps or _DEFAULT_MAX_STEPS),
    )
    _SESSIONS[sid] = sess
    sess.task_handle = asyncio.create_task(_run_pipeline(sess))
    return sid


async def _emit(sess: ResearchSession, event: dict) -> None:
    sess.history.append(event)
    await sess.queue.put(event)


async def _run_pipeline(sess: ResearchSession) -> None:
    """Main pipeline body — runs in the event loop as an asyncio.Task."""
    try:
        from openai import OpenAI

        if not _OPENAI_API_KEY:
            await _emit(sess, {"type": "error", "text": "OPENAI_API_KEY 未設定"})
            return

        oai = OpenAI(api_key=_OPENAI_API_KEY)

        # ── 1. Planner ───────────────────────────────────────────────
        await _emit(sess, {"type": "agent_status", "agent": "planner", "status": "active"})
        plan_text = await asyncio.to_thread(_call_planner, oai, sess.model, sess.task)
        await _emit(sess, {"type": "plan", "text": plan_text})
        await _emit(sess, {"type": "agent_status", "agent": "planner", "status": "done"})

        # ── 2. Browser agent ─────────────────────────────────────────
        await _emit(sess, {"type": "agent_status", "agent": "browser", "status": "active"})
        raw_result, run_stats = await _run_browser(sess)
        if run_stats:
            await _emit(sess, {"type": "run_stats", **run_stats})
        await _emit(sess, {"type": "agent_status", "agent": "browser", "status": "done"})

        # ── 3. Analyst ───────────────────────────────────────────────
        await _emit(sess, {"type": "agent_status", "agent": "analyst", "status": "active"})
        synthesis = await asyncio.to_thread(
            _call_analyst, oai, sess.model, sess.task, raw_result or "(no data collected)",
        )
        await _emit(sess, {"type": "agent_status", "agent": "analyst", "status": "done"})
        await _emit(sess, {"type": "done", "result": synthesis, "raw": raw_result or ""})

    except Exception as e:
        log.exception("research pipeline crashed sid=%s", sess.id)
        await _emit(sess, {"type": "error", "text": f"{type(e).__name__}: {e}"})
    finally:
        sess.done.set()
        # Nudge any waiting consumers so .get() wakes up and sees done.
        await sess.queue.put({"type": "__eof__"})


def _call_planner(oai, model: str, task: str) -> str:
    try:
        resp = oai.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
                {"role": "user", "content": f"健康管理師的查詢需求：{task}"},
            ],
            max_completion_tokens=4000,
        )
        txt = (resp.choices[0].message.content or "").strip()
        if not txt:
            fr = getattr(resp.choices[0], "finish_reason", "?")
            return f"(Planner 回傳空內容，finish_reason={fr})"
        return txt
    except Exception as e:
        return f"(Planner error: {type(e).__name__}: {e})"


def _call_analyst(oai, model: str, task: str, context: str) -> str:
    try:
        resp = oai.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": ANALYST_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"健康管理師的原始需求：{task}\n\n代理蒐集到的瀏覽資料：\n{context}",
                },
            ],
            max_completion_tokens=8000,
        )
        txt = (resp.choices[0].message.content or "").strip()
        if not txt:
            fr = getattr(resp.choices[0], "finish_reason", "?")
            return f"(Analyst 回傳空內容，finish_reason={fr})\n\n原始瀏覽結果：\n{context}"
        return txt
    except Exception as e:
        return f"(Analyst error: {type(e).__name__}: {e})\n\n原始瀏覽結果：\n{context}"


async def _run_browser(sess: ResearchSession) -> tuple[str, dict | None]:
    """Run the browser-use Agent with live screenshot + heartbeat streaming.

    Returns (raw_final_result, run_stats_dict_or_None).
    """
    # browser-use may call asyncio.run internally for some helpers in older
    # versions. Mirror the legacy nest_asyncio shim just in case.
    try:
        import nest_asyncio
        nest_asyncio.apply()
    except Exception:
        pass

    try:
        from browser_use import Agent, Browser, ChatOpenAI
    except Exception as e:
        await _emit(sess, {"type": "error", "text": f"browser-use import failed: {e}"})
        return "", None

    browser = Browser("chromium", headless=True)
    llm = ChatOpenAI(model=sess.model, api_key=_OPENAI_API_KEY)
    agent = Agent(task=sess.task, llm=llm, browser=browser)

    try:
        await browser.start()
    except Exception as e:
        await _emit(sess, {"type": "error", "text": f"browser start failed: {e}"})
        return "", None

    stop_event = asyncio.Event()

    async def _live_capture() -> None:
        shot_n = 0
        cached_url = ""
        cached_title = ""
        loop = asyncio.get_event_loop()
        while not stop_event.is_set():
            try:
                jpeg = await loop.run_in_executor(
                    None, lambda: browser._screenshot(timeout=2.0)
                )
                # Headless chromium emits ~1-3 KB blank JPEGs before the first
                # navigation; real page screenshots are 20-200 KB. Drop blanks
                # so the UI never shows a black frame.
                if jpeg and len(jpeg) >= 4000:
                    shot_n += 1
                    if shot_n % 4 == 1:
                        try:
                            cdp = browser._cdp()
                            r = cdp(
                                "Runtime.evaluate",
                                expression="JSON.stringify([location.href, document.title])",
                                returnByValue=True,
                            )
                            pair = json.loads(r["result"]["result"]["value"])
                            cached_url, cached_title = pair[0], pair[1]
                        except Exception:
                            pass
                    await _emit(sess, {
                        "type": "screenshot",
                        "data": base64.b64encode(jpeg).decode("ascii"),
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

    async def _heartbeat() -> None:
        tick = 0
        while not stop_event.is_set():
            tick += 1
            await _emit(sess, {"type": "heartbeat", "tick": tick})
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=1.5)
            except asyncio.TimeoutError:
                pass

    hb = asyncio.create_task(_heartbeat())
    cap = asyncio.create_task(_live_capture())

    raw_result = ""
    stats: dict | None = None
    try:
        history = await agent.run(max_steps=sess.max_steps)

        def _call(obj, name, default):
            v = getattr(obj, name, default)
            try:
                return v() if callable(v) else v
            except Exception:
                return default

        raw_result = _call(history, "final_result", "") or ""
        n_steps = _call(history, "number_of_steps", 0) or 0
        duration = _call(history, "total_duration_seconds", 0) or 0
        stats = {
            "n_steps": int(n_steps),
            "duration": round(float(duration), 1),
            "success": _call(history, "is_successful", None),
        }
    except Exception as e:
        await _emit(sess, {"type": "error", "text": f"{type(e).__name__}: {e}"})
    finally:
        stop_event.set()
        for t in (hb, cap):
            try:
                t.cancel()
            except Exception:
                pass
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass
        try:
            await browser.stop()
        except Exception:
            pass

    return raw_result, stats


# ─── SSE event generator ────────────────────────────────────────────────────
async def stream_events(sid: str) -> AsyncIterator[dict]:
    """Yield SSE-formatted dicts (`{"event": ..., "data": ...}`) for a session.

    Replays any history buffered before subscription, then follows live.
    """
    sess = _SESSIONS.get(sid)
    if not sess:
        yield {"event": "error", "data": json.dumps({"type": "error", "text": f"session {sid} not found"})}
        return

    # Replay buffered history (so a reconnecting client catches up)
    replayed = 0
    for ev in list(sess.history):
        if ev.get("type") == "__eof__":
            continue
        yield {"event": ev.get("type", "message"), "data": json.dumps(ev, ensure_ascii=False)}
        replayed += 1

    # Stream live. We use the queue, but since we may have replayed items
    # already present in history, drain by comparing length; simpler: just
    # yield everything new that comes through the queue from now on and let
    # downstream dedupe if needed. The queue only receives events that were
    # also appended to history, so to avoid duplicates we skip queue items
    # whose index < replayed_count at emit time.
    skip_remaining = replayed
    while True:
        try:
            ev = await asyncio.wait_for(sess.queue.get(), timeout=30.0)
        except asyncio.TimeoutError:
            # idle keep-alive ping so proxies don't close us
            if sess.done.is_set():
                break
            yield {"event": "heartbeat", "data": json.dumps({"type": "heartbeat", "tick": -1})}
            continue

        if ev.get("type") == "__eof__":
            break

        if skip_remaining > 0:
            skip_remaining -= 1
            continue

        yield {"event": ev.get("type", "message"), "data": json.dumps(ev, ensure_ascii=False)}
