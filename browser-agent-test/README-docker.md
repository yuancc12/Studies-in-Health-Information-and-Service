# HealthAgent · Docker

本機 Docker 執行 HealthAgent。所有 Chromium + Python + 相依都包在容器裡，不污染你本機環境。

## 1. 前置

- 已安裝 **Docker Desktop**（Windows / macOS）並開啟
- `.env` 已有 `OPENAI_API_KEY=sk-...`

## 2. 第一次 build + 啟動

在 `browser-agent-test/` 目錄下：

```bash
docker compose up --build
```

第一次大約 10-15 分鐘（下載 Python base image + Chromium）。
之後 `docker compose up` 只要 ~5 秒。

打開瀏覽器：**http://localhost:8501**

## 3. 停止

```bash
docker compose down
```

## 4. 重新 build（改了程式碼、相依）

```bash
docker compose up --build
```

## 5. 常用

```bash
# 看 log
docker compose logs -f healthagent

# 進容器 shell
docker compose exec healthagent bash

# 完全清掉（image + container）
docker compose down --rmi local
```

## 架構

```
┌──────────────────── host (Windows) ──────────────────┐
│                                                        │
│  瀏覽器 http://localhost:8501                           │
│      │                                                  │
│      ▼                                                  │
│  ┌──────────── Docker container ──────────────┐       │
│  │  Streamlit UI (port 8501)                   │       │
│  │     │                                        │       │
│  │     ├─► OpenAI API (Planner + Analyst)      │       │
│  │     │                                        │       │
│  │     └─► browser-use → Chromium (headless)   │       │
│  │              │                               │       │
│  │              └─► Browser._screenshot()      │       │
│  │                      │                       │       │
│  │                      └─► JPEG → miniplayer  │       │
│  └──────────────────────────────────────────────┘       │
└────────────────────────────────────────────────────────┘
```

Chromium 完全隔離在容器內，不會在你螢幕上出現視窗、不會動你的真實瀏覽器 session。
