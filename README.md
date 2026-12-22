# HealthAgent — Studies in Health Information and Service

本機健康管理 AI 助手。三代理瀏覽器研究流程 + LINE 病患互動 + 值班值夜報告。

## 架構

```
┌─────────────┐    ┌──────────────┐    ┌──────────────────┐
│ Next.js 15  │───▶│ FastAPI      │───▶│ SQL Server       │
│ :3000       │    │ :8000        │    │ .\SQLEXPRESS     │
│ (webapp/web)│    │ (webapp/api) │    │ (Windows auth)   │
└─────────────┘    └──────┬───────┘    └──────────────────┘
                          │
                          ▼ sys.path shim
                   ┌──────────────────┐
                   │ browser-agent-   │ ← 共用 lib（db, agent_tools,
                   │ test/*.py        │   alert_agent, webhook, …）
                   └──────────────────┘
                          │
                          ▼
                   ┌──────────────────┐
                   │ ngrok :8000      │ ← 對外公開 /webhook/line
                   │ (LINE webhook)   │
                   └──────────────────┘
```

- **前端** `webapp/web/`：Next.js 15 (App Router) + TS + Tailwind，SSE 接 `/api/research/{id}/stream`
- **後端** `webapp/api/`：FastAPI + sse-starlette，JWT + RBAC
- **共用 lib** `browser-agent-test/`：舊 Streamlit 已退役，`.py` 檔仍作為 library 被 webapp import（不要刪）
- **DB**：本機 SQL Server Express（`.\SQLEXPRESS`），走 Windows 驗證，無需密碼
- **Python venv**：`browser-agent-test/.venv/`（Python 3.12，browser-use 1.0.6）

---

## 日常啟動（3 個終端 + 1 個 ngrok）

```bash
# 終端 1：後端（非 reload，browser-use 需 ProactorEventLoop）
cd webapp/api
../../browser-agent-test/.venv/Scripts/activate
uvicorn main:app --host 127.0.0.1 --port 8000

# 終端 2：前端
cd webapp/web
npm run dev

# 終端 3：ngrok（LINE webhook 用）
ngrok http 8000
```

打開 <http://localhost:3000> → 登入 → 使用。

### 驗證三個服務

```bash
curl http://127.0.0.1:8000/docs       # 後端 → 200
curl http://127.0.0.1:3000             # 前端 → 307（middleware 轉 /login，正常）
curl http://127.0.0.1:4040/api/tunnels # ngrok 公網 URL JSON
```

### LINE Webhook 設定

每次 ngrok 重啟 URL 會變，到 LINE Developers Console 更新：

```
https://<ngrok-id>.ngrok-free.app/webhook/line
```

---

## 第一次設定（只跑一次）

```bash
# 1. 安裝後端相依
cd browser-agent-test
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r ../webapp/api/requirements.txt

# 2. 安裝前端相依
cd ../webapp/web
npm install

# 3. 準備環境檔
cp webapp/api/.env.example webapp/api/.env      # 編輯：OPENAI_API_KEY、LINE_* tokens、JWT_SECRET_KEY
cp webapp/web/.env.local.example webapp/web/.env.local  # NEXT_PUBLIC_API_URL=http://localhost:8000

# 4. 建資料庫 + 套 migrations
cd browser-agent-test
python apply_schema.py           # 建 schema.sql 的基底
cd ../webapp/api
python scripts/apply_migrations.py   # 疊加 Users/RBAC migration

# 5. 建 super_admin 帳號（互動：username / display_name / password）
python scripts/seed_admin.py
```

---

## 常見陷阱

- **後端不能用 `--reload`**：browser-use 會起 Chromium subprocess，uvicorn reloader 會強制 SelectorEventLoop，browser-use 需 ProactorEventLoop。改動後端程式碼要手動重啟。
- **Research endpoint 必須 `async`**：`routers/research.py` 的 `start()` 要是 async，不然 `asyncio.create_task` 拿不到 event loop。
- **SSE named events 要 client 註冊**：後端發 `event: agent_status` / `plan` / `screenshot` 等命名事件，前端 `lib/sse.ts` 需逐一 `addEventListener`，只用 `onmessage` 會收不到。
- **Immersive Translate 擴充功能**：會改 `<html>` attributes 造成 React hydration warning。建議在 localhost:3000 關掉，或 `layout.tsx` 的 `<html>` 加 `suppressHydrationWarning`。
- **Session in-memory**：research session 存 `services/research_pipeline.py::_SESSIONS` dict，重啟後端會清掉。
- **Ngrok free tier URL 每次都不同**：要同步到 LINE Developers Console。

---

## 檔案佈局

```
.
├── README.md                       ← 這份
├── browser-agent-test/             ← 舊 Streamlit 退役，剩下的 .py 是 webapp 的 library
│   ├── .venv/                      ← Python venv（後端也用這個）
│   ├── CLAUDE.md                   ← Claude 自動載入的專案指引
│   ├── .env                        ← 給 legacy 模組用（OPENAI_API_KEY 等）
│   ├── schema.sql, apply_schema.py ← DB 基底建立
│   ├── db.py                       ← SQLAlchemy models + engine
│   ├── agent_tools.py              ← LLM tool-calling 工具
│   ├── alert_agent.py              ← 自動值班警示代理
│   ├── shift_brief.py              ← 值班報告生成
│   ├── staff_chat.py               ← 工作人員聊天代理
│   ├── webhook.py                  ← LINE webhook 處理
│   ├── requirements.txt
│   ├── Dockerfile, docker-compose.yml, README-docker.md, README-line.md
│   └── screenshots/                ← browser-use 執行時截圖
└── webapp/
    ├── api/                        ← FastAPI backend
    │   ├── .env                    ← 後端設定
    │   ├── main.py                 ← sys.path 掛 browser-agent-test
    │   ├── routers/, services/, dependencies/, migrations/, scripts/
    │   └── requirements.txt
    └── web/                        ← Next.js frontend
        ├── .env.local              ← NEXT_PUBLIC_API_URL
        ├── app/, components/, lib/, middleware.ts
        └── package.json
```

### 已移除的舊檔（2026-12-19）

Streamlit 時代的 UI 檔案已在遷移到 Next.js 後退役，從 `browser-agent-test/` 刪除：

- `app.py` — Streamlit 主程式
- `agent_activity.py`, `alert_ui.py`, `chat_ui.py`, `patient_ui.py` — 只被 `app.py` 匯入
- `line_notify.py` — 未再被引用

如需還原：`git checkout <前次 commit> -- browser-agent-test/app.py`（其他同理）。

---

## 給下次 Claude 的備註

- 工作目錄通常是 `browser-agent-test/`（`.venv` 和 `CLAUDE.md` 都在這）
- 後端 venv 路徑：`browser-agent-test/.venv/Scripts/python.exe`
- 若前端/後端未跑，照「日常啟動」三個指令起來
- 不要把 `browser-agent-test/*.py` 當舊檔刪，它們是 webapp 的 library
- `research.py` 的 handler 必須是 `async def`，別改回 sync
- 本機 SQL Express 走 Windows 驗證，不需要在 `.env` 填 `DATABASE_URL`
