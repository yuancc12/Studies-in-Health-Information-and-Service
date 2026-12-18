---
name: browser-agent
description: Run a headless browser AI agent task
---

當使用者執行 `/browser-agent <task>` 時，請依照以下步驟操作。`$ARGUMENTS` 為使用者輸入的任務描述。

## 步驟一：確認 OPENAI_API_KEY 已設定

執行以下 Bash 指令，檢查環境變數是否存在：

```bash
if [ -z "$OPENAI_API_KEY" ]; then
  echo "錯誤：OPENAI_API_KEY 尚未設定。"
  echo ""
  echo "請使用以下其中一種方式設定："
  echo ""
  echo "方式一：本次 session 有效（終端機直接設定）"
  echo "  Windows PowerShell:"
  echo "    \$env:OPENAI_API_KEY = \"sk-proj-...\""
  echo "  Windows CMD:"
  echo "    set OPENAI_API_KEY=sk-proj-..."
  echo "  macOS / Linux:"
  echo "    export OPENAI_API_KEY=sk-proj-..."
  echo ""
  echo "方式二：永久設定（建立 .env 檔）"
  echo "  在 browser-agent-test/ 目錄下建立 .env 檔，內容為："
  echo "    OPENAI_API_KEY=sk-proj-..."
  echo ""
  echo "設定完成後，請重新執行 /browser-agent 指令。"
  exit 1
fi
echo "OPENAI_API_KEY 已設定，準備啟動代理..."
```

若變數未設定，印出說明後停止執行，不要繼續後續步驟。

## 步驟二：進入專案目錄並啟動虛擬環境，執行代理

確認 API key 存在後，執行以下 Bash 指令（注意：Windows 使用 `.venv\Scripts\python`，Linux/macOS 使用 `.venv/bin/python`）：

```bash
cd "C:/Users/Soon Yuan Chi/OneDrive/Documents/GitHub/Studies-in-Health-Information-and-Service/browser-agent-test" && \
TASK="$ARGUMENTS" && \
echo "任務：$TASK" && \
echo "正在啟動無頭瀏覽器代理，請稍候..." && \
.venv/Scripts/python - <<'PYEOF'
import asyncio, os, sys

task = os.environ.get("TASK", "")
if not task:
    # 若環境變數未傳入，改從 sys.argv 讀取（備用）
    task = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else ""

if not task:
    print("錯誤：未提供任務描述。請使用 /browser-agent <task> 格式執行。")
    sys.exit(1)

async def run():
    from browser_use import Agent, Browser, ChatOpenAI

    print(f"\n[代理啟動] 任務：{task}")
    print("[代理啟動] 建立無頭瀏覽器（headless=True）...")

    browser = Browser("chromium", headless=True)
    llm = ChatOpenAI(model="gpt-4o")
    agent = Agent(task=task, llm=llm, browser=browser)

    print("[代理啟動] 開始執行，最多 20 步...\n")

    # 攔截每一步，即時印出進度
    step_counter = [0]
    _orig_step = getattr(agent, "step", None)

    if _orig_step:
        async def _patched_step(*args, **kwargs):
            result = await _orig_step(*args, **kwargs)
            step_counter[0] += 1
            n = step_counter[0]
            info_action = f"步驟 {n}"
            info_url = ""
            try:
                hist = agent.history
                if hist and hasattr(hist, "history") and hist.history:
                    last = hist.history[-1]
                    state = getattr(last, "state", None)
                    if state:
                        info_url = getattr(state, "url", "")
                    actions = getattr(last, "model_actions", None) or getattr(last, "actions", [])
                    if actions:
                        info_action = str(actions[-1])[:200]
            except Exception:
                pass
            url_str = f" | URL：{info_url}" if info_url else ""
            print(f"  [步驟 {n}] {info_action}{url_str}")
            return result

        agent.step = _patched_step

    history = await agent.run(max_steps=20)

    print("\n[代理完成] 取得最終結果...\n")
    print("=" * 60)
    print("最終結果：")
    print("=" * 60)
    result = history.final_result() if hasattr(history, "final_result") else str(history)
    print(result if result else "（代理未回傳文字結果）")
    print("=" * 60)

    try:
        await browser.close()
    except Exception:
        pass

asyncio.run(run())
PYEOF
```

注意事項：
- 若在 macOS / Linux 環境下執行，請將 `.venv/Scripts/python` 改為 `.venv/bin/python`。
- `$ARGUMENTS` 會由 Claude Code 自動代入使用者在 `/browser-agent` 後面輸入的文字。
- 執行過程中，每個瀏覽器步驟都會即時列印動作與目前 URL。
- 執行完畢後，最終結果會以明顯分隔線框顯示。

## 步驟三：回報結果

執行完成後，將終端機輸出的「最終結果」區塊內容整理後回報給使用者，說明代理已完成任務並摘要結果。若執行過程中發生錯誤，請說明錯誤原因並建議排除方式。
