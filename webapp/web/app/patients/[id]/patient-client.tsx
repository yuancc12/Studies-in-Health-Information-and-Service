"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  Calendar,
  ChevronLeft,
  FileText,
  MessageSquare,
  Pencil,
  Phone,
  Trash2,
  User,
  UserCheck,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";

export interface PatientRow {
  patient_id?: number | string;
  patient_no?: string;
  name?: string | null;
  dob?: string | null;
  phone?: string | null;
  id_last4?: string | null;
  is_active?: boolean;
  assigned_display_name?: string | null;
  created_at?: string | null;
  [key: string]: unknown;
}

interface Message {
  // Backend `agent_tools.get_recent_messages` returns {role, content, created_at, model}.
  // We accept the legacy {direction, text, channel, message_id} shape too, so both work.
  message_id?: number | string;
  role?: "user" | "assistant" | "system" | string | null;
  direction?: "in" | "out" | string | null;
  channel?: string | null;
  content?: string | null;
  text?: string | null;
  model?: string | null;
  media_type?: string | null;
  created_at?: string | null;
}

/** Normalize a message row from either the new (role/content) or legacy
 * (direction/text) shape into what the chat bubble UI needs. */
function normalizeMessage(m: Message): {
  outgoing: boolean;
  text: string;
  channelLabel: string;
  createdAt?: string | null;
} {
  // outgoing = we (staff / AI assistant) sent it; incoming = patient (LINE user).
  let outgoing: boolean;
  if (typeof m.direction === "string") {
    outgoing = m.direction === "out";
  } else {
    outgoing = m.role === "assistant" || m.role === "system";
  }

  let text = (m.content ?? m.text ?? "").toString();
  if (!text.trim()) {
    const mt = (m.media_type ?? "").toLowerCase();
    if (mt === "image" || mt === "photo") text = "（圖片訊息）";
    else if (mt === "sticker") text = "（貼圖）";
    else if (mt === "audio" || mt === "voice") text = "（語音訊息）";
    else if (mt === "video") text = "（影片訊息）";
    else if (mt) text = `（${mt} 訊息）`;
    else text = "（無文字內容）";
  }

  let channelLabel = m.channel ?? "";
  if (!channelLabel && m.role) {
    channelLabel = m.role === "assistant" ? "AI" : m.role === "user" ? "LINE" : "";
  }

  return { outgoing, text, channelLabel, createdAt: m.created_at };
}

interface Alert {
  alert_id: number | string;
  severity: "info" | "warning" | "urgent" | string;
  status: "new" | "acked" | "dismissed" | string;
  title?: string | null;
  body?: string | null;
  created_at?: string | null;
}

// ---------- utilities ----------

import { formatDate as fmtDateOnly, formatDateTime as fmtDateTime } from "@/lib/format";
function formatDate(value?: string | null, withTime = true): string {
  return withTime ? fmtDateTime(value) : fmtDateOnly(value);
}

function calcAge(dob?: string | null): number | null {
  if (!dob) return null;
  try {
    const d = new Date(dob);
    if (Number.isNaN(d.getTime())) return null;
    const now = new Date();
    let age = now.getFullYear() - d.getFullYear();
    const m = now.getMonth() - d.getMonth();
    if (m < 0 || (m === 0 && now.getDate() < d.getDate())) age -= 1;
    return age >= 0 && age < 150 ? age : null;
  } catch {
    return null;
  }
}

function maskIdLast4(last4?: string | null): string {
  if (!last4) return "—";
  return `****${last4}`;
}

async function readError(res: Response): Promise<string> {
  try {
    const text = await res.text();
    if (!text) return `HTTP ${res.status}`;
    try {
      const data = JSON.parse(text);
      if (typeof data?.detail === "string") return data.detail;
      if (typeof data?.error === "string") return data.error;
      return text;
    } catch {
      return text;
    }
  } catch {
    return `HTTP ${res.status}`;
  }
}

// ---------- main client component ----------

export function PatientDetailClient({
  id,
  patient,
  isSuperAdmin = false,
}: {
  id: string;
  patient: PatientRow;
  isSuperAdmin?: boolean;
}) {
  const router = useRouter();
  const displayNo = patient.patient_no ?? id;
  const isInactive = patient.is_active === false;
  const [editOpen, setEditOpen] = React.useState(false);
  const [assignOpen, setAssignOpen] = React.useState(false);

  return (
    <div className="space-y-6">
      <Link
        href="/patients"
        className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ChevronLeft className="h-4 w-4" />
        返回病患中心
      </Link>

      <header className="flex items-start justify-between gap-4">
        <div>
          <div className="font-display text-sm uppercase tracking-wider text-navy-600">
            Patient
          </div>
          <h1 className="font-display text-3xl font-bold text-foreground">
            個案 #{displayNo}
          </h1>
          {patient.name && (
            <p className="mt-1 text-sm text-muted-foreground">{patient.name}</p>
          )}
        </div>
        <div className="flex items-center gap-2">
          {isInactive && <Badge variant="outline">已停用</Badge>}
          <Button size="sm" variant="outline" onClick={() => setEditOpen(true)}>
            <Pencil className="h-3.5 w-3.5" />
            編輯資料
          </Button>
          <Button size="sm" variant="outline" onClick={() => setAssignOpen(true)}>
            <UserCheck className="h-3.5 w-3.5" />
            指派負責人
          </Button>
        </div>
      </header>

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">總覽</TabsTrigger>
          <TabsTrigger value="chat">對話記錄</TabsTrigger>
          <TabsTrigger value="alerts">預警</TabsTrigger>
          <TabsTrigger value="brief">交班簡報</TabsTrigger>
          <TabsTrigger value="documents">文件記錄</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-4">
          <OverviewTab patient={patient} />
        </TabsContent>
        <TabsContent value="chat" className="mt-4">
          <ChatTab patientId={id} />
        </TabsContent>
        <TabsContent value="alerts" className="mt-4">
          <AlertsTab patientId={id} />
        </TabsContent>
        <TabsContent value="brief" className="mt-4">
          <BriefTab patientId={id} />
        </TabsContent>
        <TabsContent value="documents" className="mt-4">
          <DocumentsTab patientId={id} isSuperAdmin={isSuperAdmin} />
        </TabsContent>
      </Tabs>

      <EditPatientDialog
        open={editOpen}
        patient={patient}
        onClose={() => setEditOpen(false)}
        onSuccess={() => { setEditOpen(false); router.refresh(); }}
      />
      <AssignPatientDialog
        open={assignOpen}
        patientId={id}
        currentAssignedName={patient.assigned_display_name as string | null | undefined}
        onClose={() => setAssignOpen(false)}
        onSuccess={() => { setAssignOpen(false); router.refresh(); }}
      />
    </div>
  );
}

// ---------- Overview ----------

function OverviewTab({ patient }: { patient: PatientRow }) {
  const age = calcAge(patient.dob);
  const rows: { label: string; icon: React.ReactNode; value: React.ReactNode }[] =
    [
      {
        label: "病患編號",
        icon: <FileText className="h-4 w-4 text-navy-600" />,
        value: <span className="font-mono">{patient.patient_no ?? "—"}</span>,
      },
      {
        label: "姓名",
        icon: <User className="h-4 w-4 text-navy-600" />,
        value: (
          <div className="flex items-center gap-2">
            <span>{patient.name ?? "—"}</span>
            {patient.is_active === false ? (
              <Badge variant="outline">已停用</Badge>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-600">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                啟用中
              </span>
            )}
          </div>
        ),
      },
      {
        label: "生日 / 年齡",
        icon: <Calendar className="h-4 w-4 text-navy-600" />,
        value: (
          <span>
            {formatDate(patient.dob, false)}
            {age !== null && (
              <span className="ml-2 text-muted-foreground">({age} 歲)</span>
            )}
          </span>
        ),
      },
      {
        label: "電話",
        icon: <Phone className="h-4 w-4 text-navy-600" />,
        value: patient.phone ?? "—",
      },
      {
        label: "身分證末四碼",
        icon: <FileText className="h-4 w-4 text-navy-600" />,
        value: <span className="font-mono">{maskIdLast4(patient.id_last4)}</span>,
      },
      {
        label: "指派人員",
        icon: <User className="h-4 w-4 text-navy-600" />,
        value: patient.assigned_display_name ?? (
          <span className="text-muted-foreground">未指派</span>
        ),
      },
      {
        label: "建立時間",
        icon: <Calendar className="h-4 w-4 text-navy-600" />,
        value: formatDate(patient.created_at),
      },
    ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>基本資料</CardTitle>
      </CardHeader>
      <CardContent className="space-y-0">
        <dl className="divide-y divide-border">
          {rows.map((r) => (
            <div
              key={r.label}
              className="grid grid-cols-1 gap-1 py-3 sm:grid-cols-[180px_1fr] sm:items-center sm:gap-4"
            >
              <dt className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                {r.icon}
                {r.label}
              </dt>
              <dd className="text-sm text-foreground">{r.value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}

// ---------- Chat ----------

function ChatTab({ patientId }: { patientId: string }) {
  const [state, setState] = React.useState<{
    loading: boolean;
    error: string | null;
    messages: Message[] | null;
  }>({ loading: true, error: null, messages: null });

  const fetchChat = React.useCallback(async () => {
    try {
      const res = await fetch(
        `/api/proxy/patients/${patientId}/chat?limit=50`,
        { cache: "no-store" }
      );
      if (!res.ok) {
        const msg = await readError(res);
        setState({ loading: false, error: msg, messages: null });
        return;
      }
      const data = (await res.json()) as Message[] | unknown;
      setState({
        loading: false,
        error: null,
        messages: Array.isArray(data) ? (data as Message[]) : [],
      });
    } catch {
      setState({
        loading: false,
        error: "網路錯誤，無法載入對話記錄。",
        messages: null,
      });
    }
  }, [patientId]);

  React.useEffect(() => {
    void fetchChat();
    const interval = setInterval(() => void fetchChat(), 10_000);
    return () => clearInterval(interval);
  }, [fetchChat]);

  // Optimistically append a just-sent outgoing message so the staff sees their
  // reply immediately before the re-fetch completes.
  const appendOptimistic = React.useCallback((text: string) => {
    setState((s) => {
      const existing = s.messages ?? [];
      const next: Message = {
        message_id: `local-${Date.now()}`,
        role: "assistant",
        direction: "out",
        content: text,
        channel: "LINE",
        created_at: new Date().toISOString(),
      };
      return { ...s, messages: [...existing, next] };
    });
  }, []);

  if (state.loading) {
    return <LoadingCard label="載入對話記錄…" />;
  }
  if (state.error) {
    return (
      <div className="space-y-4">
        <InlineError message={state.error} />
        <ReplyBox
          patientId={patientId}
          recentMessages={[]}
          onSent={(txt) => {
            appendOptimistic(txt);
            void fetchChat();
          }}
        />
      </div>
    );
  }
  const msgs = state.messages ?? [];

  return (
    <div className="space-y-4">
      {msgs.length === 0 ? (
        <EmptyCard
          icon={<MessageSquare className="h-5 w-5" />}
          title="尚無對話記錄"
          description="此個案目前沒有任何對話訊息。"
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>對話記錄</CardTitle>
          </CardHeader>
          <CardContent>
            <ScrollArea className="max-h-[500px] pr-2">
              <ul className="space-y-3">
                {msgs.map((m, idx) => {
                  const norm = normalizeMessage(m);
                  const outgoing = norm.outgoing;
                  return (
                    <li
                      key={m.message_id ?? `msg-${idx}`}
                      className={
                        outgoing
                          ? "flex flex-col items-end"
                          : "flex flex-col items-start"
                      }
                    >
                      <div
                        className={
                          outgoing
                            ? "max-w-[80%] rounded-2xl rounded-tr-sm bg-gradient-to-br from-navy-600 to-navy-500 px-4 py-2 text-sm text-white shadow-soft"
                            : "max-w-[80%] rounded-2xl rounded-tl-sm bg-muted px-4 py-2 text-sm text-foreground"
                        }
                      >
                        <div className="whitespace-pre-wrap break-words">
                          {norm.text}
                        </div>
                      </div>
                      <div
                        className={
                          outgoing
                            ? "mt-1 pr-1 text-[11px] text-muted-foreground"
                            : "mt-1 pl-1 text-[11px] text-muted-foreground"
                        }
                      >
                        {norm.channelLabel ? `${norm.channelLabel} · ` : ""}
                        {formatDate(norm.createdAt)}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </ScrollArea>
          </CardContent>
        </Card>
      )}

      <ReplyBox
        patientId={patientId}
        recentMessages={msgs}
        onSent={(txt) => {
          appendOptimistic(txt);
          void fetchChat();
        }}
      />
    </div>
  );
}

function ReplyBox({
  patientId,
  recentMessages,
  onSent,
}: {
  patientId: string;
  recentMessages: Message[];
  onSent: (text: string) => void;
}) {
  const [text, setText] = React.useState("");
  const [sending, setSending] = React.useState(false);
  const [drafting, setDrafting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    const payload = text.trim();
    if (!payload) {
      setError("請先輸入回覆內容。");
      return;
    }
    setSending(true);
    setError(null);
    try {
      const res = await fetch(`/api/proxy/patients/${patientId}/line-push`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: payload }),
      });
      if (!res.ok) {
        setError(await readError(res));
        return;
      }
      setText("");
      onSent(payload);
    } catch {
      setError("網路錯誤，請稍後再試。");
    } finally {
      setSending(false);
    }
  }

  async function handleDraft() {
    setDrafting(true);
    setError(null);
    try {
      // Give the agent a short context window so the draft is relevant.
      const tail = recentMessages.slice(-6).map((m) => {
        const n = normalizeMessage(m);
        return `${n.outgoing ? "我方" : "病患"}：${n.text}`;
      }).join("\n");
      const prompt =
        `幫我擬一句繁體中文、語氣親切簡潔的 LINE 回覆給病患 ID=${patientId}。` +
        `只要回一句話，不要加解釋或標題。\n\n近期對話：\n${tail || "（無）"}`;
      const res = await fetch(`/api/proxy/chat/staff`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: prompt, history: [] }),
      });
      if (!res.ok) {
        setError(await readError(res));
        return;
      }
      const data = (await res.json()) as { reply?: string };
      const draft = (data.reply ?? "").trim();
      if (!draft) {
        setError("AI 未回傳建議內容。");
        return;
      }
      setText(draft);
    } catch {
      setError("網路錯誤，無法取得 AI 擬稿。");
    } finally {
      setDrafting(false);
    }
  }

  const disabled = sending || drafting;

  return (
    <Card>
      <CardHeader>
        <CardTitle>回覆病患</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSend} className="space-y-3">
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="直接打字回覆病患，或讓 AI 擬稿後再送出…"
            rows={3}
            disabled={disabled}
          />
          <div className="flex items-center gap-2">
            <Button type="submit" disabled={disabled || !text.trim()}>
              {sending ? "送出中…" : "送出到 LINE"}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={handleDraft}
              disabled={disabled}
            >
              {drafting ? "擬稿中…" : "AI 幫我擬稿"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

// ---------- Alerts ----------

const SEVERITY_DOT: Record<string, string> = {
  urgent: "bg-red-500",
  warning: "bg-amber-400",
  info: "bg-blue-500",
};

const STATUS_BADGE: Record<string, { variant: "outline" | "secondary"; label: string; muted?: boolean }> = {
  new: { variant: "outline", label: "待確認" },
  acked: { variant: "secondary", label: "已確認" },
  dismissed: { variant: "secondary", label: "已忽略", muted: true },
};

function AlertsTab({ patientId }: { patientId: string }) {
  const [state, setState] = React.useState<{
    loading: boolean;
    error: string | null;
    alerts: Alert[] | null;
  }>({ loading: true, error: null, alerts: null });
  const [ackTarget, setAckTarget] = React.useState<Alert | null>(null);

  const fetchAlerts = React.useCallback(async () => {
    try {
      const res = await fetch(
        `/api/proxy/patients/${patientId}/alerts?limit=50`,
        { cache: "no-store" }
      );
      if (!res.ok) {
        const msg = await readError(res);
        setState({ loading: false, error: msg, alerts: null });
        return;
      }
      const data = (await res.json()) as Alert[] | unknown;
      const arr = Array.isArray(data) ? (data as Alert[]) : [];
      arr.sort((a, b) => {
        const ta = a.created_at ? new Date(a.created_at).getTime() : 0;
        const tb = b.created_at ? new Date(b.created_at).getTime() : 0;
        return tb - ta;
      });
      setState({ loading: false, error: null, alerts: arr });
    } catch {
      setState({
        loading: false,
        error: "網路錯誤，無法載入預警清單。",
        alerts: null,
      });
    }
  }, [patientId]);

  React.useEffect(() => {
    void fetchAlerts();
    const interval = setInterval(() => void fetchAlerts(), 15_000);
    return () => clearInterval(interval);
  }, [fetchAlerts]);

  if (state.loading) return <LoadingCard label="載入預警…" />;
  if (state.error) return <InlineError message={state.error} />;
  const alerts = state.alerts ?? [];
  if (alerts.length === 0) {
    return (
      <EmptyCard
        icon={<AlertTriangle className="h-5 w-5" />}
        title="尚無預警"
        description="目前沒有任何預警紀錄。"
      />
    );
  }

  return (
    <div className="space-y-3">
      {alerts.map((a, idx) => {
        const dot = SEVERITY_DOT[a.severity] ?? "bg-slate-400";
        const statusInfo = STATUS_BADGE[a.status] ?? {
          variant: "outline" as const,
          label: a.status,
        };
        return (
          <Card key={a.alert_id ?? `alert-${idx}`}>
            <CardContent className="flex items-start gap-3 p-4">
              <span
                className={`mt-1.5 inline-block h-2.5 w-2.5 shrink-0 rounded-full ${dot}`}
                aria-hidden
              />
              <div className="flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <div className="font-display text-sm font-bold text-foreground">
                    {a.title ?? "(無標題)"}
                  </div>
                  <Badge variant={statusInfo.variant} className={statusInfo.muted ? "opacity-60" : ""}>
                    {statusInfo.label}
                  </Badge>
                  <span className="ml-auto text-xs text-muted-foreground">
                    {formatDate(a.created_at)}
                  </span>
                </div>
                {a.body && (
                  <p className="whitespace-pre-wrap text-sm text-muted-foreground">
                    {a.body}
                  </p>
                )}
                {a.status === "new" && (
                  <div className="pt-1">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => setAckTarget(a)}
                    >
                      確認
                    </Button>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        );
      })}

      <AckDialog
        alert={ackTarget}
        onClose={() => setAckTarget(null)}
        onAcked={async () => {
          setAckTarget(null);
          setState((s) => ({ ...s, loading: true }));
          await fetchAlerts();
        }}
      />
    </div>
  );
}

function AckDialog({
  alert,
  onClose,
  onAcked,
}: {
  alert: Alert | null;
  onClose: () => void;
  onAcked: () => void;
}) {
  const [notes, setNotes] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [localError, setLocalError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (alert) {
      setNotes("");
      setLocalError(null);
    }
  }, [alert]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!alert) return;
    setSubmitting(true);
    setLocalError(null);
    try {
      const res = await fetch(`/api/proxy/alerts/${alert.alert_id}/ack`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notes: notes.trim() || undefined }),
      });
      if (!res.ok) {
        setLocalError(await readError(res));
        return;
      }
      onAcked();
    } catch {
      setLocalError("網路錯誤，請稍後再試。");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={!!alert} onOpenChange={(o) => !o && onClose()}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-foreground">
            確認預警
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {alert?.title ?? ""}
          </p>
        </div>

        {localError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {localError}
          </div>
        )}

        <div>
          <label className="mb-1 block text-xs font-semibold text-muted-foreground">
            備註 (選填)
          </label>
          <Textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="例：已電話聯繫病患，狀況穩定。"
          />
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            disabled={submitting}
          >
            取消
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting ? "送出中…" : "確認"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

// ---------- Brief ----------

function BriefTab({ patientId }: { patientId: string }) {
  const [state, setState] = React.useState<{
    loading: boolean;
    error: string | null;
    brief: Record<string, unknown> | null;
  }>({ loading: true, error: null, brief: null });

  React.useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`/api/proxy/patients/${patientId}/brief`, {
          cache: "no-store",
        });
        if (!res.ok) {
          const msg = await readError(res);
          if (!cancelled)
            setState({ loading: false, error: msg, brief: null });
          return;
        }
        const data = (await res.json()) as unknown;
        if (!cancelled)
          setState({
            loading: false,
            error: null,
            brief:
              data && typeof data === "object"
                ? (data as Record<string, unknown>)
                : null,
          });
      } catch {
        if (!cancelled)
          setState({
            loading: false,
            error: "網路錯誤，無法載入交班簡報。",
            brief: null,
          });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [patientId]);

  if (state.loading) return <LoadingCard label="載入交班簡報…" />;
  if (state.error) return <InlineError message={state.error} />;
  const brief = state.brief;
  const keys = brief ? Object.keys(brief) : [];
  if (!brief || keys.length === 0) {
    return (
      <EmptyCard
        icon={<FileText className="h-5 w-5" />}
        title="無最新交班資料"
        description="目前尚未產生交班簡報。"
      />
    );
  }

  return (
    <div className="space-y-4">
      {keys.map((k) => (
        <Card key={k}>
          <CardHeader>
            <CardTitle className="capitalize">
              {formatBriefKey(k)}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <BriefSection value={brief[k]} />
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

const BRIEF_KEY_LABELS: Record<string, string> = {
  patient: "個案資料",
  recent_messages: "近期訊息",
  recent_alerts: "近期預警",
  summary: "摘要",
  handover: "交班重點",
  notes: "備註",
};

function formatBriefKey(k: string): string {
  return BRIEF_KEY_LABELS[k] ?? k.replace(/_/g, " ");
}

function BriefSection({ value }: { value: unknown }) {
  if (value == null || value === "") {
    return <p className="text-sm text-muted-foreground">（無資料）</p>;
  }
  if (typeof value === "string") {
    return (
      <p className="whitespace-pre-wrap text-sm text-foreground">{value}</p>
    );
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return <p className="text-sm text-foreground">{String(value)}</p>;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <p className="text-sm text-muted-foreground">（無資料）</p>;
    }
    return (
      <ul className="space-y-2">
        {value.map((item, idx) => (
          <li
            key={idx}
            className="rounded-lg border border-border bg-muted/40 p-3 text-sm"
          >
            {typeof item === "string" || typeof item === "number" ? (
              <span>{String(item)}</span>
            ) : (
              <pre className="whitespace-pre-wrap break-words font-mono text-xs text-foreground">
                {JSON.stringify(item, null, 2)}
              </pre>
            )}
          </li>
        ))}
      </ul>
    );
  }
  if (typeof value === "object") {
    const obj = value as Record<string, unknown>;
    const entries = Object.entries(obj);
    if (entries.length === 0) {
      return <p className="text-sm text-muted-foreground">（無資料）</p>;
    }
    return (
      <dl className="divide-y divide-border">
        {entries.map(([k, v]) => (
          <div
            key={k}
            className="grid grid-cols-1 gap-1 py-2 sm:grid-cols-[160px_1fr] sm:items-start sm:gap-4"
          >
            <dt className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              {formatBriefKey(k)}
            </dt>
            <dd className="text-sm text-foreground">
              {typeof v === "string" || typeof v === "number" || typeof v === "boolean" ? (
                <span className="whitespace-pre-wrap">{String(v)}</span>
              ) : (
                <pre className="whitespace-pre-wrap break-words rounded-md bg-muted/40 p-2 font-mono text-xs">
                  {JSON.stringify(v, null, 2)}
                </pre>
              )}
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return null;
}

// ---------- Documents ----------

const DOC_TYPE_LABEL: Record<string, string> = {
  medical_order: "醫囑",
  lab_result: "檢驗報告",
  discharge_summary: "出院摘要",
  clinical_note: "臨床筆記",
  other: "其他",
};

interface DocumentRow {
  doc_id: number;
  patient_id: number;
  title: string;
  doc_type: string;
  preview?: string | null;
  content?: string | null;
  created_at?: string | null;
}

function DocumentsTab({
  patientId,
  isSuperAdmin,
}: {
  patientId: string;
  isSuperAdmin: boolean;
}) {
  const [state, setState] = React.useState<{
    loading: boolean;
    error: string | null;
    docs: DocumentRow[];
  }>({ loading: true, error: null, docs: [] });
  const [expanded, setExpanded] = React.useState<number | null>(null);
  const [createOpen, setCreateOpen] = React.useState(false);
  const [editTarget, setEditTarget] = React.useState<DocumentRow | null>(null);
  const [deleting, setDeleting] = React.useState<number | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);
  const [selectedType, setSelectedType] = React.useState<string>("all");
  const [searchText, setSearchText] = React.useState<string>("");

  const fetchDocs = React.useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const res = await fetch(`/api/proxy/patients/${patientId}/documents`, {
        cache: "no-store",
      });
      if (!res.ok) {
        const msg = await readError(res);
        setState({ loading: false, error: msg, docs: [] });
        return;
      }
      const data = (await res.json()) as DocumentRow[];
      setState({ loading: false, error: null, docs: Array.isArray(data) ? data : [] });
    } catch {
      setState({ loading: false, error: "網路錯誤，無法載入文件記錄。", docs: [] });
    }
  }, [patientId]);

  React.useEffect(() => {
    void fetchDocs();
  }, [fetchDocs]);

  async function handleDelete(docId: number) {
    if (!window.confirm("確定要刪除此文件？此操作無法復原。")) return;
    setDeleting(docId);
    setActionError(null);
    try {
      const res = await fetch(`/api/proxy/patients/${patientId}/documents/${docId}`, {
        method: "DELETE",
      });
      if (!res.ok) {
        setActionError(await readError(res));
        return;
      }
      await fetchDocs();
    } catch {
      setActionError("網路錯誤，請稍後再試。");
    } finally {
      setDeleting(null);
    }
  }

  const filteredDocs = state.docs.filter((doc) => {
    const matchType = selectedType === "all" || doc.doc_type === selectedType;
    const matchSearch = !searchText.trim() || doc.title.toLowerCase().includes(searchText.toLowerCase());
    return matchType && matchSearch;
  });

  if (state.loading) return <LoadingCard label="載入文件記錄…" />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <select
          value={selectedType}
          onChange={(e) => setSelectedType(e.target.value)}
          className="rounded-xl border border-border bg-white px-3 py-1.5 text-sm shadow-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/10"
        >
          <option value="all">所有類型</option>
          {Object.entries(DOC_TYPE_LABEL).map(([v, l]) => (
            <option key={v} value={v}>{l}</option>
          ))}
        </select>
        <input
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          placeholder="搜尋標題…"
          className="flex-1 min-w-[140px] rounded-xl border border-border bg-white px-3 py-1.5 text-sm shadow-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/10"
        />
        {isSuperAdmin && (
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            新增文件
          </Button>
        )}
      </div>

      {actionError && <InlineError message={actionError} />}
      {state.error && <InlineError message={state.error} />}

      {filteredDocs.length === 0 ? (
        <EmptyCard
          icon={<FileText className="h-5 w-5" />}
          title="尚無文件記錄"
          description="此個案目前沒有任何文件記錄。"
        />
      ) : (
        <div className="space-y-3">
          {filteredDocs.map((doc) => (
            <Card key={doc.doc_id}>
              <CardContent className="p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-display text-sm font-bold text-foreground">
                        {doc.title}
                      </span>
                      <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                        {DOC_TYPE_LABEL[doc.doc_type] ?? doc.doc_type}
                      </span>
                      <span className="ml-auto text-xs text-muted-foreground">
                        {formatDate(doc.created_at)}
                      </span>
                    </div>
                    {expanded === doc.doc_id ? (
                      <div className="mt-2 space-y-2">
                        <p className="whitespace-pre-wrap text-sm text-foreground">
                          {doc.content ?? doc.preview ?? "（無內容）"}
                        </p>
                        <button onClick={() => setExpanded(null)} className="text-xs text-primary hover:underline">
                          收起
                        </button>
                      </div>
                    ) : (
                      <div className="mt-1">
                        <p className="line-clamp-2 text-sm text-muted-foreground">
                          {doc.preview ?? doc.content ?? ""}
                        </p>
                        <button
                          onClick={() => {
                            setExpanded(doc.doc_id);
                            if (!doc.content) {
                              fetch(`/api/proxy/patients/${patientId}/documents/${doc.doc_id}`)
                                .then((r) => r.ok ? r.json() : null)
                                .then((d: DocumentRow | null) => {
                                  if (d) setState((s) => ({ ...s, docs: s.docs.map((x) => x.doc_id === d.doc_id ? { ...x, content: d.content } : x) }));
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
                  {isSuperAdmin && (
                    <div className="flex shrink-0 gap-1">
                      <button
                        onClick={() => setEditTarget(doc)}
                        className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                        title="編輯文件"
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => void handleDelete(doc.doc_id)}
                        disabled={deleting === doc.doc_id}
                        className="rounded p-1 text-muted-foreground hover:bg-red-50 hover:text-red-600 disabled:opacity-40"
                        title="刪除文件"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {isSuperAdmin && createOpen && (
        <CreateDocDialog
          open={createOpen}
          patientId={patientId}
          onClose={() => setCreateOpen(false)}
          onSuccess={() => { setCreateOpen(false); void fetchDocs(); }}
        />
      )}
      {isSuperAdmin && editTarget && (
        <EditDocDialog
          doc={editTarget}
          patientId={patientId}
          onClose={() => setEditTarget(null)}
          onSuccess={() => {
            setEditTarget(null);
            void fetchDocs();
          }}
        />
      )}
    </div>
  );
}

function CreateDocDialog({
  open,
  patientId,
  onClose,
  onSuccess,
}: {
  open: boolean;
  patientId: string;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [title, setTitle] = React.useState("");
  const [docType, setDocType] = React.useState("clinical_note");
  const [content, setContent] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [localError, setLocalError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (open) {
      setTitle("");
      setDocType("clinical_note");
      setContent("");
      setLocalError(null);
    }
  }, [open]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) { setLocalError("標題不可為空。"); return; }
    if (!content.trim()) { setLocalError("內容不可為空。"); return; }
    setSubmitting(true);
    setLocalError(null);
    try {
      const res = await fetch(`/api/proxy/patients/${patientId}/documents`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), doc_type: docType, content: content.trim() }),
      });
      if (!res.ok) { setLocalError(await readError(res)); return; }
      onSuccess();
    } catch {
      setLocalError("網路錯誤，請稍後再試。");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-foreground">新增文件記錄</h2>
          <p className="mt-1 text-sm text-muted-foreground">新增後將自動加入 RAG 索引，可供 AI 查詢。</p>
        </div>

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
            placeholder="例：2026-12-22 門診醫囑"
            disabled={submitting}
            required
          />
        </label>

        <label className="block">
          <span className="mb-1 block text-xs font-semibold text-muted-foreground">文件類型</span>
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            disabled={submitting}
            className="w-full rounded-xl border border-border bg-white px-3 py-2 text-sm shadow-sm outline-none transition-all focus:border-primary focus:ring-2 focus:ring-primary/10 disabled:opacity-50"
          >
            {Object.entries(DOC_TYPE_LABEL).map(([v, l]) => (
              <option key={v} value={v}>{l}</option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="mb-1 block text-xs font-semibold text-muted-foreground">
            內容 <span className="text-red-500">*</span>
          </span>
          <Textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="輸入文件全文…"
            rows={8}
            disabled={submitting}
            required
          />
        </label>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>取消</Button>
          <Button type="submit" disabled={submitting}>{submitting ? "儲存中…" : "儲存"}</Button>
        </div>
      </form>
    </Dialog>
  );
}

function EditDocDialog({
  doc,
  patientId,
  onClose,
  onSuccess,
}: {
  doc: DocumentRow;
  patientId: string;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [title, setTitle] = React.useState(doc.title);
  const [docType, setDocType] = React.useState(doc.doc_type);
  const [content, setContent] = React.useState(doc.content ?? "");
  const [loadingContent, setLoadingContent] = React.useState(!doc.content);
  const [submitting, setSubmitting] = React.useState(false);
  const [localError, setLocalError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (doc.content) { setContent(doc.content); setLoadingContent(false); return; }
    fetch(`/api/proxy/patients/${patientId}/documents/${doc.doc_id}`)
      .then((r) => r.ok ? r.json() : null)
      .then((d: DocumentRow | null) => { if (d) setContent(d.content ?? ""); })
      .catch(() => null)
      .finally(() => setLoadingContent(false));
  }, [doc.doc_id, doc.content, patientId]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) { setLocalError("標題不可為空。"); return; }
    const body: Record<string, string> = {};
    if (title.trim() !== doc.title) body.title = title.trim();
    if (docType !== doc.doc_type) body.doc_type = docType;
    if (content.trim() !== (doc.content ?? "")) body.content = content.trim();
    if (Object.keys(body).length === 0) { onClose(); return; }
    setSubmitting(true);
    setLocalError(null);
    try {
      const res = await fetch(`/api/proxy/patients/${patientId}/documents/${doc.doc_id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) { setLocalError(await readError(res)); return; }
      onSuccess();
    } catch {
      setLocalError("網路錯誤，請稍後再試。");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      {loadingContent ? (
        <div className="py-8 text-center text-sm text-muted-foreground">載入文件內容…</div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <div>
            <h2 className="font-display text-xl font-bold text-foreground">編輯文件</h2>
            <p className="mt-1 text-sm text-muted-foreground">修改後將自動更新 RAG 索引。</p>
          </div>
          {localError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{localError}</div>
          )}
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-muted-foreground">標題 <span className="text-red-500">*</span></span>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} disabled={submitting} required />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-muted-foreground">文件類型</span>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              disabled={submitting}
              className="w-full rounded-xl border border-border bg-white px-3 py-2 text-sm shadow-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/10 disabled:opacity-50"
            >
              {Object.entries(DOC_TYPE_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-muted-foreground">內容 <span className="text-red-500">*</span></span>
            <Textarea value={content} onChange={(e) => setContent(e.target.value)} rows={8} disabled={submitting} required />
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>取消</Button>
            <Button type="submit" disabled={submitting}>{submitting ? "儲存中…" : "儲存"}</Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}

// ---------- shared pieces ----------

function LoadingCard({ label }: { label: string }) {
  return (
    <Card>
      <CardContent className="py-10 text-center text-sm text-muted-foreground">
        {label}
      </CardContent>
    </Card>
  );
}

function InlineError({ message }: { message: string }) {
  return (
    <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
      {message}
    </div>
  );
}

function EmptyCard({
  icon,
  title,
  description,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
}) {
  return (
    <Card>
      <CardContent className="flex flex-col items-center gap-2 py-10 text-center">
        <div className="flex h-10 w-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
          {icon}
        </div>
        <div className="font-display text-sm font-bold text-foreground">
          {title}
        </div>
        <div className="text-xs text-muted-foreground">{description}</div>
      </CardContent>
    </Card>
  );
}

// ---------- EditPatientDialog ----------

function EditPatientDialog({
  open,
  patient,
  onClose,
  onSuccess,
}: {
  open: boolean;
  patient: PatientRow;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [name, setName] = React.useState("");
  const [dob, setDob] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [idLast4, setIdLast4] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [localError, setLocalError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (open) {
      setName((patient.name as string | null) ?? "");
      setDob((patient.dob as string | null) ?? "");
      setPhone((patient.phone as string | null) ?? "");
      setIdLast4((patient.id_last4 as string | null) ?? "");
      setLocalError(null);
    }
  }, [open, patient]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) {
      setLocalError("姓名不可為空。");
      return;
    }
    setSubmitting(true);
    setLocalError(null);
    try {
      const body: Record<string, string | null> = {
        name: name.trim(),
        dob: dob.trim() || null,
        phone: phone.trim() || null,
        id_last4: idLast4.trim() || null,
      };
      const res = await fetch(`/api/proxy/patients/${patient.patient_id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        setLocalError(await readError(res));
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
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-foreground">編輯個案資料</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            病歷號：<span className="font-mono font-semibold">{patient.patient_no}</span>
          </p>
        </div>

        {localError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {localError}
          </div>
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block sm:col-span-2">
            <span className="mb-1 block text-xs font-semibold text-muted-foreground">
              姓名 <span className="text-red-500">*</span>
            </span>
            <Input value={name} onChange={(e) => setName(e.target.value)} required disabled={submitting} />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-muted-foreground">出生日期</span>
            <Input type="date" value={dob} onChange={(e) => setDob(e.target.value)} disabled={submitting} />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-muted-foreground">身分證末 4 碼</span>
            <Input value={idLast4} onChange={(e) => setIdLast4(e.target.value)} maxLength={4} placeholder="1234" disabled={submitting} />
          </label>
          <label className="block sm:col-span-2">
            <span className="mb-1 block text-xs font-semibold text-muted-foreground">聯絡電話</span>
            <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="09xx-xxx-xxx" disabled={submitting} />
          </label>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>取消</Button>
          <Button type="submit" disabled={submitting}>{submitting ? "儲存中…" : "儲存"}</Button>
        </div>
      </form>
    </Dialog>
  );
}

// ---------- AssignPatientDialog ----------

interface AssignableUser {
  user_id: number;
  display_name: string;
  role: string;
}

function AssignPatientDialog({
  open,
  patientId,
  currentAssignedName,
  onClose,
  onSuccess,
}: {
  open: boolean;
  patientId: string;
  currentAssignedName?: string | null;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [users, setUsers] = React.useState<AssignableUser[]>([]);
  const [loading, setLoading] = React.useState(false);
  const [fetchError, setFetchError] = React.useState<string | null>(null);
  const [selectedId, setSelectedId] = React.useState<string>("");
  const [submitting, setSubmitting] = React.useState(false);
  const [localError, setLocalError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!open) return;
    setSelectedId("");
    setLocalError(null);
    setLoading(true);
    setFetchError(null);
    fetch("/api/proxy/users/assignable")
      .then((r) => (r.ok ? r.json() : r.text().then((t) => Promise.reject(t))))
      .then((data: { items: AssignableUser[] }) => {
        setUsers(data.items ?? []);
      })
      .catch((e: unknown) => {
        setFetchError(typeof e === "string" ? e : "無法載入人員清單");
      })
      .finally(() => setLoading(false));
  }, [open]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setLocalError(null);
    try {
      const userId = selectedId === "" ? null : Number(selectedId);
      const res = await fetch(`/api/proxy/patients/${patientId}/assign`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: userId }),
      });
      if (!res.ok) {
        setLocalError(await readError(res));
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
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-foreground">指派負責人</h2>
          {currentAssignedName && (
            <p className="mt-1 text-sm text-muted-foreground">
              目前：<span className="font-semibold text-foreground">{currentAssignedName}</span>
            </p>
          )}
        </div>

        {localError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {localError}
          </div>
        )}

        {fetchError ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
            {fetchError}
          </div>
        ) : loading ? (
          <p className="text-sm text-muted-foreground">載入人員清單…</p>
        ) : (
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted-foreground">選擇負責人員</label>
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              disabled={submitting}
              className="w-full rounded-xl border border-border bg-white px-3 py-2 text-sm shadow-sm outline-none transition-all focus:border-primary focus:ring-2 focus:ring-primary/10 disabled:opacity-50"
            >
              <option value="">— 解除指派 —</option>
              {users.map((u) => (
                <option key={u.user_id} value={String(u.user_id)}>
                  {u.display_name}
                </option>
              ))}
            </select>
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>取消</Button>
          <Button type="submit" disabled={submitting || loading || !!fetchError}>
            {submitting ? "指派中…" : "確認指派"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

