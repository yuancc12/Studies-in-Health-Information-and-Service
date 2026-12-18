# HealthAgent FastAPI backend

FastAPI backend that wraps the existing `browser-agent-test/` Python logic and
serves the Next.js frontend (expected at `http://localhost:3000`).

It does **not** rewrite the legacy code — modules under `browser-agent-test/`
are imported as a library via a `sys.path` shim in `main.py`.

## Quick start

```bash
# From webapp/api/
python -m venv .venv
.venv\Scripts\activate         # Windows
# source .venv/bin/activate    # macOS/Linux

pip install -r requirements.txt

cp .env.example .env
# edit .env — set OPENAI_API_KEY, DATABASE_*, LINE_* as needed

uvicorn main:app --reload --port 8000
```

API docs will be at <http://localhost:8000/docs>.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/research` | Kick off a Planner → Browser → Analyst run; returns `session_id` |
| GET  | `/api/research/{session_id}/stream` | SSE stream of pipeline events |
| GET  | `/api/research/{session_id}` | Session status snapshot |
| GET  | `/api/patients` | List patients (`?q=`, `?status=active\|inactive\|all`) |
| POST | `/api/patients` | Create patient |
| GET  | `/api/patients/{id}` | Patient summary (card) |
| PATCH| `/api/patients/{id}` | Partial update |
| DELETE | `/api/patients/{id}` | Soft delete (sets `is_active=False`) |
| GET  | `/api/patients/{id}/chat` | Recent LINE messages |
| GET  | `/api/patients/{id}/alerts` | Patient-scoped alerts |
| GET  | `/api/patients/{id}/brief` | Full card + recent messages + recent alerts |
| GET  | `/api/alerts` | List alerts (`?status=`, `?severity=`) |
| GET  | `/api/alerts/{id}` | Alert detail |
| POST | `/api/alerts/{id}/ack` | Acknowledge alert |
| GET  | `/api/alerts/brief/snapshot` | Raw shift-brief data (no LLM) |
| POST | `/api/alerts/brief/generate` | AI-written shift-brief markdown |
| POST | `/api/chat/staff` | Staff ↔ AI agent turn (tool-calling) |
| POST | `/api/chat/staff/confirm-push` | Dispatch an AI-drafted LINE push |
| GET  | `/api/system/agent-activity` | Autonomous AgentAction timeline |
| GET  | `/api/system/db-health` | DB smoke test |
| POST | `/webhook/line` | LINE Messaging webhook callback |

## SSE event schema (research stream)

The research stream emits these event types (`event:` line = `type`):

```jsonc
{"type": "agent_status", "agent": "planner|browser|analyst", "status": "waiting|active|done"}
{"type": "plan", "text": "..."}
{"type": "screenshot", "data": "<base64 jpeg>", "url": "...", "title": "...", "num": 1}
{"type": "heartbeat", "tick": 1}
{"type": "run_stats", "n_steps": 10, "duration": 42.3, "success": true}
{"type": "done", "result": "...", "raw": "..."}
{"type": "error", "text": "..."}
```

## Architecture notes

* `main.py` prepends `../../browser-agent-test` to `sys.path` so the service
  layer can `import db`, `import agent_tools`, etc. The legacy package is
  untouched.
* Research session IDs live in an **in-memory dict** (see
  `services/research_pipeline.py :: _SESSIONS`). Restarting the server drops
  active sessions — intentional for v1.
* The pipeline uses `asyncio.Queue` end-to-end (no background threads blocking
  the event loop).
* `sse-starlette`'s `EventSourceResponse` handles the SSE framing.
* `nest_asyncio.apply()` is called inside the browser step for parity with
  the legacy code (some `browser-use` helpers run their own event loops).

## Legacy modules wrapped

| Legacy module | Wrapped by |
|---|---|
| `db.py` | `services/db_service.py` (SQLAlchemy models, `session_scope`) |
| `agent_tools.py` | `services/db_service.py` + `routers/chat.py` |
| `alert_agent.py` | auto-runs via legacy `webhook.py` on inbound LINE events |
| `webhook.py` | `routers/webhook.py` re-exposes `/callback` as `/webhook/line` |
| `shift_brief.py` | `services/db_service.py :: generate_shift_brief` |
| `staff_chat.py` | `routers/chat.py :: staff_chat_turn` |
| `app.py :: run_agent_in_thread` | `services/research_pipeline.py` (rewritten for asyncio) |

## What this scaffold does NOT include

* Tests
* Docker
* Authentication / RBAC
* Persistent research session history (only in-memory for v1)
