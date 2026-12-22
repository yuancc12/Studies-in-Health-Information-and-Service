# CLAUDE.md — browser-agent-test

## 現況

這個資料夾**不再是**獨立的 Streamlit 應用。
它現在是 `webapp/api`（FastAPI）透過 `sys.path` shim 匯入的 **shared library**。

舊 Streamlit UI（`app.py`、`*_ui.py`、`agent_activity.py`、`line_notify.py`）已於 2026-12-19 刪除。
Next.js + FastAPI 版本在 `../webapp/` 下。

**完整啟動流程、架構圖、常見陷阱**：見 repo 根 [`../README.md`](../README.md)。

---

## 這個資料夾裡還有什麼

| 檔案 | 角色 | 被誰 import |
|---|---|---|
| `db.py` | SQLAlchemy models + engine（SQL Express / Windows auth） | webapp 全站 |
| `agent_tools.py` | LLM tool-calling 工具 | `webapp/api/routers/chat.py`, `services/db_service.py` |
| `alert_agent.py` | 值班警示自動處理 | `webhook.py` (lazy) |
| `shift_brief.py` | 值班交班報告生成 | `webapp/api/services/db_service.py` |
| `staff_chat.py` | 工作人員聊天代理 | `webapp/api/routers/chat.py` |
| `webhook.py` | LINE webhook 處理 | `webapp/api/routers/webhook.py` |
| `schema.sql` + `apply_schema.py` | DB 基底建立 | 手動 bootstrap |
| `.venv/` | Python 3.12 venv（browser-use 1.0.6） | 後端 uvicorn 也用這個 |
| `.env` | legacy 模組的 env（OPENAI_API_KEY, LINE_* 等） | 自動被 `dotenv.load_dotenv` 讀 |
| `screenshots/` | browser-use 執行時的截圖產出 | 執行期產生 |
| `requirements.txt` | lib 相依（browser-use、langchain-openai 等） | pip install |

Docker / LINE legacy 參考文件：`README-docker.md`, `README-line.md`。

---

## 給 Claude 的紀律

- **不要刪 `*.py`**——除非確認 grep 整個 `webapp/` 沒 import。它們不是舊碼，是 library。
- **venv 在這裡**：`.venv/Scripts/python.exe`。webapp 後端也用它（不要在 `webapp/api/` 另開 venv）。
- **DB 不用 `.env` 填**：`DATABASE_URL` 空字串時 `db.py` fallback 到本機 `.\SQLEXPRESS` + Trusted_Connection=yes，直接用。
- **啟後端時 cwd 要在 `webapp/api/`**，不是這裡——`main.py` 的 sys.path shim 是相對路徑 `../../browser-agent-test`。
- **後端不能 `--reload`**：browser-use 的 Chromium subprocess 需 Windows ProactorEventLoop，uvicorn reloader 會換成 SelectorEventLoop 導致崩潰。
- **若 `webhook.py` / `alert_agent.py` 要改**：記得它們同時被舊路徑和 webapp 用，別引入 webapp-only 的 import 進來造成循環依賴。
