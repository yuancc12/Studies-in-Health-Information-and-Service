# CLAUDE.md — Browser Agent Test

## 專案簡介

本專案是一個基於 Streamlit 的網頁應用程式，讓使用者輸入任意目標，由三個 AI 代理（規劃者 → 瀏覽器 → 分析師）協同執行，透過無頭 Chromium 瀏覽器自動完成網路任務並回傳分析結果。

---

## 如何執行

```bash
# 1. 啟動虛擬環境
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux

# 2. 設定 OpenAI API 金鑰
set OPENAI_API_KEY=sk-...     # Windows
# export OPENAI_API_KEY=sk-... # macOS/Linux

# 3. 啟動應用程式
streamlit run app.py
```

---

## 系統架構：三代理流程

```
使用者輸入目標
      │
      ▼
┌─────────────┐
│   Planner   │  純 LLM，將目標分解為可執行的瀏覽器步驟清單
└──────┬──────┘
       │
       ▼
┌─────────────┐
│   Browser   │  使用 browser-use 驅動無頭 Chromium，逐步執行操作
└──────┬──────┘    （每步自動截圖存入 screenshots/）
       │
       ▼
┌─────────────┐
│   Analyst   │  純 LLM，彙整瀏覽器回傳的資料並產生最終報告
└─────────────┘
```

---

## 關鍵檔案說明

| 檔案 / 目錄 | 說明 |
|---|---|
| `app.py` | Streamlit UI 主程式，負責多代理協調與結果顯示 |
| `requirements.txt` | 固定版本相依套件（`browser-use==1.0.6`、`streamlit`、`langchain-openai` 等） |
| `.venv/` | Python 3.12 虛擬環境，所有套件安裝於此 |
| `screenshots/` | 瀏覽器每步操作自動儲存的 PNG 截圖 |

---

## 截圖機制

Browser 代理每執行一個瀏覽器動作後，會自動將當前頁面截圖儲存為：

```
screenshots/step_NN_timestamp.png
```

例如：`screenshots/step_01_20241218_153042.png`

截圖依序編號（`NN` 為零填充流水號），可用於除錯或呈現執行過程。

---

## 新增功能指引

| 要擴充的功能 | 修改位置 |
|---|---|
| 修改規劃邏輯或提示詞 | `app.py` 中 `Planner` 代理的 system prompt |
| 新增瀏覽器操作能力 | `app.py` 中 `Browser` 代理設定，參考 `browser-use` 文件 |
| 調整分析報告格式 | `app.py` 中 `Analyst` 代理的 system prompt |
| 新增 UI 元件或輸入欄位 | `app.py` 頂部的 Streamlit UI 區塊 |
| 新增套件相依 | `requirements.txt`（並執行 `pip install -r requirements.txt`） |
