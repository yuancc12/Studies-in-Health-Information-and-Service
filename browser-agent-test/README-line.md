# HealthAgent · LINE 綁定設定指南

本指南帶你從零開到患者可以在 LINE 綁定病患身分。

---

## 架構總覽

```
手機 LINE                       你的電腦
  │                                │
  │ 1. 掃 QR 加好友                   │
  ├────────► LINE Platform ───┐       │
  │                            │ 2. webhook     │
  │ 4. 看回覆                  │ POST /callback │
  │◄───────  LINE Platform ◄───┤       │
  │                            │       │
  │                            ▼       │
  │                     ┌──────────────┴──┐
  │                     │ ngrok tunnel    │
  │                     │ https://<你的>  │
  │                     │   .ngrok-free.app
  │                     └────────┬────────┘
  │                              │ 轉發到 localhost:8502
  │                              ▼
  │                     ┌─────────────────┐
  │                     │ webhook.py      │
  │                     │ FastAPI :8502   │
  │                     │   ↓             │
  │                     │ SQL Server      │
  │                     │ HealthAgent DB  │
  │                     └─────────────────┘
```

---

## Step 1 · 拿 LINE 憑證

到 [LINE Developer Console](https://developers.line.biz/console/) 用你的 LINE 帳號登入。

### 1-1 建 Provider
- 右上角 **Create** → **Create a new provider**
- 名字：`HealthAgent Dev`（隨便）

### 1-2 建 Messaging API Channel
- 進到你剛建的 Provider → **Create a Messaging API channel**
- 填：
  - **Channel name**：`HealthAgent 健康管理`
  - **Channel description**：健康管理 AI 助手
  - **Category** → Healthcare
  - **Subcategory** → 隨便選

### 1-3 複製三個值

| 複製位置 | 貼到 `.env` 哪一行 |
|---|---|
| **Messaging API** tab 最下 → Channel access token (long-lived) → 按 **Issue** | `LINE_CHANNEL_ACCESS_TOKEN=...` |
| **Basic settings** tab → Channel secret | `LINE_CHANNEL_SECRET=...` |
| **Basic settings** tab → Your user ID (U 開頭 32 字元) | `LINE_DEFAULT_USER_ID=U...` |

### 1-4 用手機 LINE 掃 QR 加好友
**Messaging API** tab 中間的 QR code，用手機 LINE 掃，加官方帳號為好友。
> ⚠️ 不加好友的話 webhook 跟推播都會失敗。

---

## Step 2 · 建 DB（只需一次）

確認 SQL Server (SQLEXPRESS) 有在跑。然後：

```powershell
.venv\Scripts\python.exe apply_schema.py
```

應該看到 `done: N ok, 0 warn` 以及一張表清單。

---

## Step 3 · 裝 ngrok

LINE Platform 只打 HTTPS 公網 URL，所以本機 webhook 要靠 ngrok 暴露。

**安裝（擇一）**：

```powershell
# A) winget（Windows 11 內建，最快）
winget install ngrok.ngrok

# B) 手動：https://ngrok.com/download → Windows 64-bit → 解壓到 C:\ngrok\ → 加入 PATH
```

> 裝完**關掉這個 PowerShell 視窗再重開**，PATH 才會重讀。

**版本要求**：ngrok agent 至少 **3.31.0**。檢查並升級：

```powershell
ngrok version
# 太舊的話：
ngrok update
# 或：
winget upgrade ngrok.ngrok
```

**註冊拿 authtoken**：
1. 去 https://dashboard.ngrok.com/signup 免費註冊
2. 登入後左側 **Your Authtoken** 複製
3. 執行一次：

```powershell
ngrok config add-authtoken <你的 authtoken>
```

---

## Step 4 · 啟動 webhook server

開一個 PowerShell：

```powershell
cd "C:\Users\Soon Yuan Chi\OneDrive\Documents\GitHub\Studies-in-Health-Information-and-Service\browser-agent-test"
.venv\Scripts\python.exe webhook.py
```

看到：
```
INFO: Uvicorn running on http://0.0.0.0:8502
```
就 OK。保持這個視窗開著。

---

## Step 5 · 啟動 ngrok tunnel

**另開**一個 PowerShell：

```powershell
ngrok http 8502
```

看到：
```
Forwarding    https://xxxx-xx-xx-xx-xx.ngrok-free.app -> http://localhost:8502
```

**複製那個 `https://xxxx-...ngrok-free.app` URL** — 下一步要貼到 LINE Console。
> ⚠️ 免費版 ngrok 每次重啟 URL 都會變，每次都要回 LINE Console 更新。

---

## Step 6 · 設定 LINE webhook URL

回到 LINE Console → 你的 Channel → **Messaging API** tab：

1. **Webhook URL** 填：`https://xxxx-...ngrok-free.app/callback`（記得加 `/callback`）
2. 按 **Verify** → 應該看到 `Success`
3. **Use webhook** → 切到 **Enabled**
4. **Auto-reply messages** → 切到 **Disabled**（不然 LINE 預設自動回覆會蓋掉我們的回應）
5. **Greeting messages** → 切到 **Disabled**（我們的 follow 事件已經會回歡迎訊息）

---

## Step 7 · 測試綁定流程

> ⚠️ **測試時 webhook.py + ngrok 兩個 terminal 必須同時開著**，少一個都不會收到訊息。
> 建議 3 個 PowerShell 並排：
> - A: `.venv\Scripts\python.exe webhook.py`（Step 4）
> - B: `ngrok http 8502`（Step 5）
> - C: 之後跑 `streamlit run app.py` 管病患（可選）

拿你自己的手機 LINE 開剛加的官方帳號：

| 你傳給 LINE | 預期回應 |
|---|---|
| （剛加好友） | 歡迎訊息 + 綁定說明 |
| `幫助` | 顯示指令列表（未綁定版） |
| `hello` | 👋 提示輸入「登入賬號」 |
| `登入賬號` | 🔐 進入登入模式 + 格式說明 |
| `P0001/1234/1958-03-15` | ✅ 綁定成功！歡迎 王大明 |
| `狀態` | 📊 顯示綁定資訊 |
| `隨便一句話` | （AI 諮詢開發中）echo 你的訊息 |
| `解除綁定` | 🔓 已解除綁定 |

---

## 測試資料（seed 患者）

`schema.sql` 已塞了三筆測試病患，可用來跑綁定：

| 病號 | 姓名 | 身分證後4 | 生日 | 完整綁定字串 |
|---|---|---|---|---|
| P0001 | 王大明 | 1234 | 1958-03-15 | `P0001/1234/1958-03-15` |
| P0002 | 林美玉 | 5678 | 1972-07-22 | `P0002/5678/1972-07-22` |
| P0003 | 陳志成 | 9012 | 1965-11-08 | `P0003/9012/1965-11-08` |

---

## 平常怎麼開發？

**三個 terminal 視窗並存**：

| 視窗 | 跑什麼 | Port |
|---|---|---|
| 1 | `streamlit run app.py` | 8501 |
| 2 | `.venv\Scripts\python.exe webhook.py` | 8502 |
| 3 | `ngrok http 8502` | - |

Streamlit 給你管病患 / 查資料；webhook 處理 LINE 訊息；ngrok 把 webhook 轉成公網 URL。

---

## 偵錯

**webhook log 看不到訊息進來？**
1. LINE Console 的 Webhook URL 對不對（**有沒有加 `/callback` 結尾**）
2. ngrok 視窗是不是還開著（重啟後 URL 會變，記得回 Console 更新）
3. webhook.py terminal 還在跑嗎（看到 `Uvicorn running on http://0.0.0.0:8502`）
4. **Use webhook** 有沒有 Enabled
5. 按 **Verify** 要看到 `Success`

**ngrok 回 `ERR_NGROK_121` / `agent version too old`？**
Agent 版本 < 3.31.0。跑 `ngrok update` 或 `winget upgrade ngrok.ngrok`。

**回「invalid signature」？**
`LINE_CHANNEL_SECRET` 填錯，再去 Console 複製一次。

**回「綁定失敗 — 身分證後4碼不符」？**
看 patient table 的 `id_last4` 欄位，或是在 Streamlit 的 👤 病患管理頁改資料。

**回「HTTP 400」或完全沒回應？**
開 webhook log，有 python exception 就能看到。

---

## 安全注意

- `.env` **絕對不能**進 git（已經加到 `.gitignore`）
- `LINE_CHANNEL_SECRET` 外洩等於任何人能偽造 webhook 事件
- Production 要換成固定網域 + 正式 SSL，不用 ngrok
- `id_last4` 和 `dob` 在 DB 是明碼 — demo 可接受，正式部署要加密
