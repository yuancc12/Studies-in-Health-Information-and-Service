"""Background loop that polls UserReminder every 30s and LINE-pushes due rows.

One-user system — all pushes target `LINE_DEFAULT_USER_ID`.

Started by the FastAPI lifespan hook in main.py. The `stop` event lets
graceful shutdown interrupt the 30s sleep immediately.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime

from services import reminders_service

# Legacy helper — importable via sys.path shim in main.py.
from agent_tools import _line_push  # type: ignore  # noqa: E402

log = logging.getLogger("reminder_scheduler")

POLL_INTERVAL_SECONDS = 30


async def scheduler_loop(stop: asyncio.Event) -> None:
    """Poll UserReminder every 30s; LINE-push each due row.

    Semantics:
      - Uses utcnow() for comparison; migration stores naive UTC.
      - Any exception inside the per-row loop is caught — one bad row
        cannot kill the scheduler.
      - On push failure, the row is left pending (fired_at stays NULL) so
        the next cycle retries it. If LINE_DEFAULT_USER_ID is missing we
        just log and skip; rows keep retrying until configured.
    """
    log.info("reminder_scheduler: starting (interval=%ss)", POLL_INTERVAL_SECONDS)

    while not stop.is_set():
        try:
            now = datetime.now()

            # ── 1. Staff self-reminders (UserReminder → LINE_DEFAULT_USER_ID) ──
            line_user_id = (os.getenv("LINE_DEFAULT_USER_ID") or "").strip()
            due = reminders_service.fetch_due(now)

            if due and not line_user_id:
                log.warning(
                    "reminder_scheduler: %d due self-reminder(s) but LINE_DEFAULT_USER_ID not set — skipping",
                    len(due),
                )
            else:
                for row in due:
                    rid = row.get("reminder_id")
                    try:
                        title = row.get("title") or ""
                        body = row.get("body") or ""
                        text = f"🔔 {title}\n{body}".rstrip()
                        ok, detail = _line_push(line_user_id=line_user_id, text=text)
                        if ok:
                            reminders_service.mark_fired(rid)
                            log.info(
                                "reminder_scheduler: fired self rid=%s title=%r",
                                rid, title[:60],
                            )
                        else:
                            log.warning(
                                "reminder_scheduler: push failed rid=%s detail=%s — will retry",
                                rid, detail,
                            )
                    except Exception:
                        log.exception(
                            "reminder_scheduler: unexpected error on self rid=%s", rid,
                        )

            # ── 2. Patient reminders (Reminder → patient's bound LINE) ──────
            due_patient = reminders_service.fetch_due_patient(now)
            for row in due_patient:
                rid = row.get("reminder_id")
                patient_line_id = row.get("line_user_id") or ""
                try:
                    if not patient_line_id:
                        log.warning(
                            "reminder_scheduler: patient rid=%s has no LINE binding — skipping", rid,
                        )
                        continue
                    title = row.get("title") or ""
                    body = row.get("body") or ""
                    text = f"🔔 {title}\n{body}".rstrip()
                    ok, detail = _line_push(line_user_id=patient_line_id, text=text)
                    if ok:
                        reminders_service.mark_patient_fired(rid, row.get("repeat_rule"))
                        log.info(
                            "reminder_scheduler: fired patient rid=%s title=%r",
                            rid, title[:60],
                        )
                    else:
                        log.warning(
                            "reminder_scheduler: patient push failed rid=%s detail=%s — will retry",
                            rid, detail,
                        )
                except Exception:
                    log.exception(
                        "reminder_scheduler: unexpected error on patient rid=%s", rid,
                    )

        except Exception:
            log.exception("reminder_scheduler: tick failed")

        # Interruptible sleep — wait() returns True iff stop was set.
        try:
            await asyncio.wait_for(stop.wait(), timeout=POLL_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            pass

    log.info("reminder_scheduler: stopped")


__all__ = ["scheduler_loop"]
