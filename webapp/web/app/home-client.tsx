"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Compass, FileText, Globe2, Trash2 } from "lucide-react";
import { Hero } from "@/components/hero";
import { DisclaimerBanner } from "@/components/disclaimer-banner";
import { AgentCards } from "@/components/agent-cards";
import { LiveBrowser, type LiveFrame } from "@/components/live-browser";
import { MiniPlayer } from "@/components/mini-player";
import { ChatInput } from "@/components/chat-input";
import { ResearchProgress, phaseFromStatuses } from "@/components/research-progress";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import {
  batchRisk,
  decideRoute,
  researchStreamUrl,
  sendStaffChat,
  startResearch,
  type BatchRiskResult,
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

interface RiskSummary { high: number; medium: number; low: number; unassessed: number; total: number }

export function HomeClient({ isSuperAdmin }: { isSuperAdmin: boolean }) {
  const [task, setTask] = useState("");
  const [riskSummary, setRiskSummary] = useState<RiskSummary | null>(null);
  const [batchLoading, setBatchLoading] = useState(false);
  const [batchResult, setBatchResult] = useState<BatchRiskResult | null>(null);
  const [batchError, setBatchError] = useState<string | null>(null);

  const fetchRiskSummary = () =>
    fetch("/api/proxy/risk/summary", { cache: "no-store" })
      .then((r) => r.ok ? r.json() as Promise<RiskSummary> : null)
      .then((d) => { if (d) setRiskSummary(d); })
      .catch(() => null);

  useEffect(() => { fetchRiskSummary(); }, []);

  async function handleBatchRisk() {
    setBatchLoading(true);
    setBatchResult(null);
    setBatchError(null);
    try {
      const r = await batchRisk();
      setBatchResult(r);
      await fetchRiskSummary();
    } catch (err) {
      setBatchError(err instanceof Error ? err.message : "批次評估失敗，請稍後再試");
    } finally {
      setBatchLoading(false);
    }
  }
  const [run, setRun] = useState<RunState>(INITIAL);
  const closeRef = useRef<(() => void) | null>(null);
  const [log, setLog] = useState<LogEntry[]>([]);

  useEffect(() => () => closeRef.current?.(), []);

  const handleEvent = useCallback((ev: ResearchEvent) => {
    if (ev.type === "done" || ev.type === "error") {
      closeRef.current?.();
      closeRef.current = null;
    }
    setRun((prev) => {
      // stop updating screenshot after done
      if (prev.status === "done" && ev.type === "screenshot") return prev;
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

      {riskSummary && (
        <div className="space-y-2">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              { label: "高風險", count: riskSummary.high, color: "border-red-200 bg-red-50 text-red-700", tier: "high" },
              { label: "中風險", count: riskSummary.medium, color: "border-amber-200 bg-amber-50 text-amber-700", tier: "medium" },
              { label: "低風險", count: riskSummary.low, color: "border-emerald-200 bg-emerald-50 text-emerald-700", tier: "low" },
              { label: "未評估", count: riskSummary.unassessed, color: "border-gray-200 bg-gray-50 text-gray-500", tier: "unassessed" },
            ].map(({ label, count, color, tier }) => (
              <a
                key={label}
                href={`/patients?tier=${tier}`}
                className={`rounded-xl border px-4 py-3 transition-all hover:shadow-md hover:scale-105 cursor-pointer ${color}`}
              >
                <div className="text-xs font-semibold uppercase tracking-wider opacity-70">{label}</div>
                <div className="mt-1 text-3xl font-extrabold tabular-nums">{count}</div>
                <div className="mt-0.5 text-xs opacity-60">共 {riskSummary.total} 位在管 →</div>
              </a>
            ))}
          </div>
          {isSuperAdmin && (
            <div className="flex items-center gap-3 pt-1">
              <Button
                size="sm"
                variant="outline"
                onClick={handleBatchRisk}
                disabled={batchLoading}
              >
                {batchLoading ? "評估中…" : "批次評估全部病患"}
              </Button>
              {batchResult && !batchLoading && (
                <span className="text-xs text-muted-foreground">
                  已完成 {batchResult.processed} 位 — 高風險 {batchResult.high}、中風險 {batchResult.medium}、低風險 {batchResult.low}
                  {batchResult.errors > 0 && <span className="text-amber-600">（{batchResult.errors} 筆失敗）</span>}
                </span>
              )}
              {batchError && !batchLoading && (
                <span className="text-sm text-destructive ml-2">{batchError}</span>
              )}
            </div>
          )}
        </div>
      )}

      <Tabs defaultValue="assistant">
        <TabsList>
          <TabsTrigger value="assistant">AI 助手</TabsTrigger>
          {isSuperAdmin && (
            <TabsTrigger value="kb">知識庫文件</TabsTrigger>
          )}
        </TabsList>

        <TabsContent value="assistant" className="mt-4 space-y-8">
          <Card>
            <CardContent className="p-6">
              <ChatInput value={task} onChange={setTask} onSubmit={onSubmit} busy={busy} />
            </CardContent>
          </Card>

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
        </TabsContent>

        {isSuperAdmin && (
          <TabsContent value="kb" className="mt-4">
            <KbTab />
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}

// ─── Knowledge Base Tab ────────────────────────────────────────────────────

interface KbFile {
  filename: string;
  title: string;
  preview: string;
  size: number;
}

function KbTab() {
  const [files, setFiles] = useState<KbFile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [fullContents, setFullContents] = useState<Record<string, string>>({});
  const [deleting, setDeleting] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const fetchFiles = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/proxy/kb", { cache: "no-store" });
      if (!res.ok) {
        setError(`載入失敗 (${res.status})`);
        return;
      }
      setFiles((await res.json()) as KbFile[]);
    } catch {
      setError("網路錯誤，無法載入知識庫。");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void fetchFiles(); }, [fetchFiles]);

  async function handleDelete(filename: string) {
    if (!window.confirm(`確定刪除「${filename}」？此操作會同步更新 RAG 索引。`)) return;
    setDeleting(filename);
    setActionError(null);
    try {
      const res = await fetch(`/api/proxy/kb/${encodeURIComponent(filename)}`, {
        method: "DELETE",
      });
      if (!res.ok) {
        const t = await res.text().catch(() => "");
        setActionError(t || `刪除失敗 (${res.status})`);
        return;
      }
      await fetchFiles();
    } catch {
      setActionError("網路錯誤，請稍後再試。");
    } finally {
      setDeleting(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-display text-lg font-bold text-foreground">醫院知識庫</h2>
          <p className="text-xs text-muted-foreground">
            這裡的文件會自動加入 RAG 索引，AI 助手可在回答時引用。
          </p>
        </div>
        <Button size="sm" onClick={() => setShowCreate(true)}>
          新增文件
        </Button>
      </div>

      {actionError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          {actionError}
        </div>
      )}

      {loading ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            載入知識庫…
          </CardContent>
        </Card>
      ) : error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : files.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-2 py-10 text-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
              <FileText className="h-5 w-5" />
            </div>
            <div className="font-display text-sm font-bold text-foreground">尚無知識庫文件</div>
            <div className="text-xs text-muted-foreground">按「新增文件」上傳第一份資料。</div>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {files.map((f) => (
            <Card key={f.filename}>
              <CardContent className="p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-display text-sm font-bold text-foreground">
                        {f.title}
                      </span>
                      <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                        {(f.size / 1024).toFixed(1)} KB
                      </span>
                      <span className="font-mono text-[11px] text-muted-foreground">
                        {f.filename}
                      </span>
                    </div>
                    {expanded === f.filename ? (
                      <div className="mt-2 space-y-2">
                        <pre className="whitespace-pre-wrap rounded-lg bg-muted/40 p-3 font-sans text-xs text-foreground">
                          {fullContents[f.filename] ?? f.preview}
                          {!fullContents[f.filename] && f.size > 400 && "\n\n載入全文中…"}
                        </pre>
                        <button onClick={() => setExpanded(null)} className="text-xs text-primary hover:underline">
                          收起
                        </button>
                      </div>
                    ) : (
                      <div className="mt-1">
                        <p className="line-clamp-2 text-sm text-muted-foreground">{f.preview}</p>
                        <button
                          onClick={() => {
                            setExpanded(f.filename);
                            if (!fullContents[f.filename]) {
                              fetch(`/api/proxy/kb/${encodeURIComponent(f.filename)}`)
                                .then((r) => r.ok ? r.json() : null)
                                .then((d: { content: string } | null) => {
                                  if (d?.content) setFullContents((prev) => ({ ...prev, [f.filename]: d.content }));
                                })
                                .catch(() => null);
                            }
                          }}
                          className="mt-0.5 text-xs text-primary hover:underline"
                        >
                          展開全文
                        </button>
                      </div>
                    )}
                  </div>
                  <button
                    onClick={() => void handleDelete(f.filename)}
                    disabled={deleting === f.filename}
                    className="shrink-0 rounded p-1 text-muted-foreground hover:bg-red-50 hover:text-red-600 disabled:opacity-40"
                    title="刪除"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {showCreate && (
        <CreateKbDialog
          onClose={() => setShowCreate(false)}
          onSuccess={() => { setShowCreate(false); void fetchFiles(); }}
        />
      )}
    </div>
  );
}

function CreateKbDialog({
  onClose,
  onSuccess,
}: {
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) { setLocalError("標題不可為空。"); return; }
    if (!content.trim()) { setLocalError("內容不可為空。"); return; }
    setSubmitting(true);
    setLocalError(null);
    try {
      const res = await fetch("/api/proxy/kb", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), content: content.trim() }),
      });
      if (!res.ok) {
        const t = await res.text().catch(() => "");
        setLocalError(t || `建立失敗 (${res.status})`);
        return;
      }
      onSuccess();
    } catch {
      setLocalError("網路錯誤，請稍後再試。");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <Card className="w-full max-w-2xl shadow-xl">
        <CardHeader>
          <CardTitle>新增知識庫文件</CardTitle>
          <p className="text-xs text-muted-foreground">
            儲存後自動更新 RAG 索引，AI 可立即引用此文件。
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-4">
            {localError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {localError}
              </div>
            )}
            <label className="block">
              <span className="mb-1 block text-xs font-semibold text-muted-foreground">
                標題 <span className="text-red-500">*</span>
              </span>
              <Input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="例：急診轉介規則"
                disabled={submitting}
                required
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-xs font-semibold text-muted-foreground">
                內容 <span className="text-red-500">*</span>
              </span>
              <Textarea
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder="輸入文件全文（支援 Markdown 格式）…"
                rows={10}
                disabled={submitting}
                required
              />
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
                取消
              </Button>
              <Button type="submit" disabled={submitting}>
                {submitting ? "儲存中…" : "儲存並建立索引"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
