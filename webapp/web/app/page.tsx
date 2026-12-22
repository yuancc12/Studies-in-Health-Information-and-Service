"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Compass, Globe2 } from "lucide-react";
import { Hero } from "@/components/hero";
import { DisclaimerBanner } from "@/components/disclaimer-banner";
import { AgentCards } from "@/components/agent-cards";
import { LiveBrowser, type LiveFrame } from "@/components/live-browser";
import { MiniPlayer } from "@/components/mini-player";
import { ChatInput } from "@/components/chat-input";
import { ResearchProgress, phaseFromStatuses } from "@/components/research-progress";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import {
  decideRoute,
  researchStreamUrl,
  sendStaffChat,
  startResearch,
  type RouteDecision,
} from "@/lib/api";
import { openResearchStream } from "@/lib/sse";
import type { AgentKey, AgentStatus, ResearchEvent } from "@/lib/types";

const DEFAULT_MODEL = "gpt-6.3-astra-healthcare";

type Status = "idle" | "deciding" | "running" | "done" | "error";
type LogEntry =
  | { role: "user" | "assistant"; text: string }
  | { role: "decision"; mode: "direct" | "research"; reason: string };

interface RunState {
  status: Status;
  mode: "research" | "staff" | null;
  statuses: Partial<Record<AgentKey, AgentStatus>>;
  plan: string | null;
  frame: LiveFrame;
  tick: number;
  nSteps: number;
  duration: number;
  result: string | null;
  error: string | null;
}

const INITIAL: RunState = {
  status: "idle",
  mode: null,
  statuses: {},
  plan: null,
  frame: { dataUrl: null, url: "", title: "", shotNum: 0 },
  tick: 0,
  nSteps: 0,
  duration: 0,
  result: null,
  error: null,
};

export default function Page() {
  const [task, setTask] = useState("");
  const [run, setRun] = useState<RunState>(INITIAL);
  const closeRef = useRef<(() => void) | null>(null);
  const [log, setLog] = useState<LogEntry[]>([]);

  useEffect(() => () => closeRef.current?.(), []);

  const handleEvent = useCallback((ev: ResearchEvent) => {
    setRun((prev) => {
      switch (ev.type) {
        case "agent_status":
          return { ...prev, statuses: { ...prev.statuses, [ev.agent]: ev.status } };
        case "plan":
          return { ...prev, plan: ev.text };
        case "screenshot":
          return {
            ...prev,
            frame: {
              dataUrl: `data:image/jpeg;base64,${ev.data}`,
              url: ev.url,
              title: ev.title,
              shotNum: ev.num,
            },
          };
        case "heartbeat":
          return { ...prev, tick: ev.tick };
        case "run_stats":
          return { ...prev, nSteps: ev.n_steps, duration: ev.duration };
        case "done":
          return { ...prev, result: ev.result, status: "done" };
        case "error":
          return { ...prev, error: ev.text, status: "error" };
        default:
          return prev;
      }
    });
  }, []);

  const runResearch = useCallback(
    async (msg: string) => {
      closeRef.current?.();
      setRun({ ...INITIAL, status: "running", mode: "research" });
      try {
        const { session_id } = await startResearch(msg, { model: DEFAULT_MODEL });
        const close = openResearchStream(researchStreamUrl(session_id), {
          onEvent: handleEvent,
          onError: () => {
            setRun((prev) =>
              prev.status === "done" || prev.status === "error"
                ? prev
                : {
                    ...prev,
                    error: "與後端的即時連線中斷，請確認後端是否在 localhost:8000 運行。",
                    status: "error",
                  }
            );
          },
        });
        closeRef.current = close;
      } catch (err) {
        const m = err instanceof Error ? err.message : "無法啟動研究";
        setRun((prev) => ({ ...prev, error: `啟動失敗：${m}`, status: "error" }));
      }
    },
    [handleEvent]
  );

  const runStaff = useCallback(async (msg: string) => {
    setRun((prev) => ({ ...prev, status: "running", mode: "staff" }));
    try {
      const { reply } = await sendStaffChat(msg);
      setLog((l) => [...l, { role: "assistant", text: reply }]);
      setRun((prev) => ({ ...prev, status: "idle", mode: null }));
    } catch (err) {
      const m = err instanceof Error ? err.message : "送出失敗";
      setLog((l) => [...l, { role: "assistant", text: `(錯誤：${m})` }]);
      setRun((prev) => ({ ...prev, status: "idle", mode: null }));
    }
  }, []);

  const onSubmit = useCallback(async () => {
    const msg = task.trim();
    if (!msg) return;
    closeRef.current?.();
    setLog((l) => [...l, { role: "user", text: msg }]);
    setTask("");

    // Phase 1 — routing decision (fast; gpt-4o-mini)
    setRun((prev) => ({ ...prev, status: "deciding", mode: null }));
    let decision: RouteDecision;
    try {
      decision = await decideRoute(msg);
    } catch {
      decision = { mode: "direct", reason: "判斷連線失敗，先直接回答" };
    }
    setLog((l) => [
      ...l,
      { role: "decision", mode: decision.mode, reason: decision.reason },
    ]);

    // Phase 2 — run whichever pipeline the router picked
    if (decision.mode === "research") await runResearch(msg);
    else await runStaff(msg);
  }, [task, runResearch, runStaff]);

  const researchActive =
    run.mode === "research" &&
    (run.status === "running" || run.status === "done" || run.status === "error");
  const phase = phaseFromStatuses(run.statuses, run.status === "done");
  const busy = run.status === "deciding" || run.status === "running";

  return (
    <div className="space-y-8">
      <Hero />
      <DisclaimerBanner />

      <div className="flex flex-wrap items-center justify-end gap-2 text-xs text-muted-foreground">
        <Badge variant="navy">模型 · {DEFAULT_MODEL}</Badge>
        <Badge variant="outline">API · localhost:8000</Badge>
      </div>

      <Card>
        <CardContent className="p-6">
          <ChatInput value={task} onChange={setTask} onSubmit={onSubmit} busy={busy} />
        </CardContent>
      </Card>

      {/* Conversation log: user / decision / assistant bubbles */}
      {log.length > 0 && (
        <div className="space-y-3">
          {log.map((m, i) => {
            if (m.role === "user") {
              return (
                <div
                  key={i}
                  className="ml-auto max-w-[80%] rounded-2xl bg-gradient-to-br from-navy-600 to-navy-500 px-4 py-3 text-sm text-white shadow-soft"
                >
                  {m.text}
                </div>
              );
            }
            if (m.role === "decision") {
              const isResearch = m.mode === "research";
              return (
                <div
                  key={i}
                  className="mx-auto flex max-w-[86%] items-center gap-3 rounded-2xl border border-dashed border-navy-200 bg-navy-50/60 px-4 py-2.5 text-xs text-navy-800"
                >
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white text-navy-600">
                    {isResearch ? (
                      <Globe2 className="h-3.5 w-3.5" />
                    ) : (
                      <Compass className="h-3.5 w-3.5" />
                    )}
                  </span>
                  <div className="leading-relaxed">
                    <div className="font-semibold">
                      AI 判斷 · {isResearch ? "需要上網查權威資料" : "可直接回答"}
                    </div>
                    <div className="text-navy-700/80">{m.reason}</div>
                  </div>
                </div>
              );
            }
            // assistant
            return (
              <div
                key={i}
                className="mr-auto max-w-[80%] rounded-2xl border bg-white px-4 py-3 text-sm text-foreground shadow-soft"
              >
                {m.text}
              </div>
            );
          })}

          {run.status === "deciding" && (
            <div className="mr-auto max-w-[80%] rounded-2xl border bg-white px-4 py-3 text-sm text-muted-foreground shadow-soft">
              <span className="inline-flex items-center gap-2">
                <span className="h-2 w-2 animate-pulse-dot rounded-full bg-navy-500" />
                AI 正在判斷最佳回答方式…
              </span>
            </div>
          )}
          {busy && run.mode === "staff" && (
            <div className="mr-auto max-w-[80%] rounded-2xl border bg-white px-4 py-3 text-sm text-muted-foreground shadow-soft">
              <span className="inline-flex items-center gap-2">
                <span className="h-2 w-2 animate-pulse-dot rounded-full bg-navy-500" />
                助手思考中…
              </span>
            </div>
          )}
        </div>
      )}

      {/* Research pipeline UI */}
      {researchActive && (
        <>
          <ResearchProgress phase={phase} />

          <details className="group rounded-2xl border bg-white p-4 shadow-soft">
            <summary className="flex cursor-pointer items-center justify-between text-sm font-semibold text-foreground">
              <span className="inline-flex items-center gap-2">
                <span className="font-display">查看 AI 代理詳情</span>
                <span className="text-[11px] font-normal text-muted-foreground">
                  (三位代理即時狀態)
                </span>
              </span>
              <span className="text-xs text-muted-foreground transition-transform group-open:rotate-180">
                ▾
              </span>
            </summary>
            <div className="mt-4">
              <AgentCards statuses={run.statuses} />
            </div>
          </details>

          {run.plan && (
            <div className="rounded-2xl border border-blue-200 plan-gradient p-6 shadow-soft">
              <div className="mb-2 flex items-center gap-2 font-display text-base font-bold text-navy-700">
                健康策略規劃師 · 查詢策略
              </div>
              <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-700">
                {run.plan}
              </pre>
            </div>
          )}

          <LiveBrowser
            frame={run.frame}
            done={run.status === "done"}
            model={DEFAULT_MODEL}
            tick={run.tick}
            nSteps={run.nSteps}
            duration={run.duration}
          />

          {run.result && (
            <div className="relative rounded-3xl border border-gold-300 result-gradient p-8 shadow-gold">
              <h3 className="font-display text-xl font-bold text-amber-800">
                健康資訊分析師 · 專業報告
              </h3>
              <div className="mt-4 whitespace-pre-wrap text-[15px] leading-relaxed text-amber-950">
                {run.result}
              </div>
            </div>
          )}

          {run.error && (
            <div className="rounded-2xl border border-red-200 bg-red-50 p-5 text-sm text-red-700">
              <strong className="font-semibold">執行錯誤：</strong>
              {run.error}
            </div>
          )}

          <MiniPlayer
            frame={run.frame}
            done={run.status === "done"}
            model={DEFAULT_MODEL}
          />
        </>
      )}
    </div>
  );
}
