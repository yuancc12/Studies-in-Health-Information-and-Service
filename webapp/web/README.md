# HealthAgent Web (Next.js 15)

繁體中文的健康管理 AI 助手前端，取代原本的 Streamlit 版本。

## 執行方式

```bash
cd webapp/web
npm install
npm run dev
```

打開 http://localhost:3000

## 環境變數

複製 `.env.local.example` 為 `.env.local` 並視需要調整：

```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## 架構

- Next.js 15 (App Router) + React 19 + TypeScript
- Tailwind 3 + shadcn-style primitives（本地元件，無外部 CLI 依賴）
- SSE 串接後端 `/api/research/{id}/stream` 以接收代理狀態、計畫、即時瀏覽器截圖與最終報告
- 頁面：
  - `/` 　　　AI 助手（研究模式 + 值班模式）
  - `/patients`   病患中心（開發中）
  - `/patients/[id]`  病患詳情（開發中）
  - `/system`   系統監控（開發中）
