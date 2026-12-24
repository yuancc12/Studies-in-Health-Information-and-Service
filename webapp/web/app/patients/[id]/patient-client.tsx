"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  BarChart3,
  Calendar,
  ChevronLeft,
  FileText,
  MessageSquare,
  Pencil,
  Phone,
  Stethoscope,
  Trash2,
  User,
  UserCheck,
} from "lucide-react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as ChartTooltip,
  ResponsiveContainer,
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
} from "recharts";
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
import {
  listDiagnoses,
  createDiagnosis,
  updateDiagnosis,
  deleteDiagnosis,
  analyzePatient,
  type DiagnosisRow,
  type DeteriorationSignal,
} from "@/lib/api";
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
          <TabsTrigger value="risk">風險評估</TabsTrigger>
          <TabsTrigger value="diagnoses">診斷紀錄</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-4">
          <OverviewTab patient={patient} patientId={id} />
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
        <TabsContent value="risk" className="mt-4">
          <RiskTab patientId={id} dob={patient.dob} />
        </TabsContent>
        <TabsContent value="diagnoses" className="mt-4">
          <DiagnosesTab patientId={id} />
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

function OverviewTab({ patient, patientId }: { patient: PatientRow; patientId: string }) {
  const age = calcAge(patient.dob);
  const [signal, setSignal] = React.useState<DeteriorationSignal | null>(null);
  const [signalLoading, setSignalLoading] = React.useState(false);
  const [signalError, setSignalError] = React.useState<string | null>(null);

  async function handleAnalyze() {
    setSignalLoading(true);
    setSignalError(null);
    try {
      const res = await analyzePatient(patientId);
      setSignal(res);
    } catch (e: unknown) {
      setSignalError(e instanceof Error ? e.message : String(e));
    } finally {
      setSignalLoading(false);
    }
  }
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

  const signalColor: Record<string, string> = {
    attention: "border-amber-300 bg-amber-50",
    normal: "border-emerald-300 bg-emerald-50",
    unknown: "border-gray-200 bg-gray-50",
  };
  const signalLabel: Record<string, string> = {
    attention: "需注意",
    normal: "正常",
    unknown: "未知",
  };
  const levelLabel = ["正常", "輕微注意", "需主動追蹤", "緊急介入"];

  return (
    <div className="space-y-4">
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

      <Card>
        <CardHeader className="flex flex-row items-center justify-between pb-3">
          <CardTitle className="text-base">近期惡化信號分析<span className="text-xs text-muted-foreground font-normal ml-2">AI 生成 · 請以臨床判斷為準</span></CardTitle>
          <Button size="sm" variant="outline" onClick={handleAnalyze} disabled={signalLoading}>
            {signalLoading ? "分析中…" : "分析近期信號"}
          </Button>
        </CardHeader>
        <CardContent>
          {signalError && (
            <p className="text-sm text-destructive">{signalError}</p>
          )}
          {!signal && !signalError && (
            <p className="text-sm text-muted-foreground">點擊「分析近期信號」以執行 AI 惡化偵測。</p>
          )}
          {signal && (
            <div className={`rounded-lg border p-4 space-y-3 ${signalColor[signal.signal] ?? signalColor.unknown}`}>
              {signal.error && (
                <p className="text-xs text-destructive mb-2">分析錯誤：{signal.error}</p>
              )}
              <div className="flex items-center gap-3 flex-wrap">
                <span className="text-sm font-semibold">
                  信號：{signalLabel[signal.signal] ?? signal.signal}
                </span>
                <Badge variant="outline" className="text-xs">
                  嚴重度 {signal.level}／3 — {levelLabel[signal.level] ?? ""}
                </Badge>
                {signal.contact_overdue && (
                  <Badge variant="default" className="text-xs bg-red-600 hover:bg-red-700">聯繫逾期</Badge>
                )}
              </div>

              {signal.key_findings.length > 0 && (
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-1">主要觀察</p>
                  <ul className="space-y-0.5">
                    {signal.key_findings.map((f, i) => (
                      <li key={i} className="text-sm">• {f}</li>
                    ))}
                  </ul>
                </div>
              )}

              {signal.suggested_action && (
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-1">建議行動</p>
                  <p className="text-sm">{signal.suggested_action}</p>
                </div>
              )}

              <div className="flex flex-wrap gap-4 pt-1 border-t border-current/10 text-xs text-muted-foreground">
                <span>
                  建議聯繫頻率：每 {signal.recommended_contact_days} 天
                </span>
                <span>
                  距上次聯繫：{signal.last_contact_days != null ? `${signal.last_contact_days} 天` : "無記錄"}
                </span>
                <span>
                  分析時間：{new Date(signal.analyzed_at).toLocaleString("zh-TW")}
                </span>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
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

const COMMON_ICD10 = [
  { code: "E11", desc: "第2型糖尿病" },
  { code: "E10", desc: "第1型糖尿病" },
  { code: "I10", desc: "原發性高血壓" },
  { code: "I11", desc: "高血壓性心臟病" },
  { code: "I25", desc: "慢性缺血性心臟病" },
  { code: "I20", desc: "心絞痛" },
  { code: "I21", desc: "急性心肌梗塞" },
  { code: "I50", desc: "心臟衰竭" },
  { code: "I63", desc: "腦梗塞" },
  { code: "I64", desc: "腦中風（未特指）" },
  { code: "J43", desc: "肺氣腫" },
  { code: "J44", desc: "慢性阻塞性肺病（COPD）" },
  { code: "J45", desc: "氣喘" },
  { code: "N18", desc: "慢性腎臟病（CKD）" },
  { code: "E78", desc: "高脂血症" },
  { code: "K21", desc: "胃食道逆流（GERD）" },
  { code: "F32", desc: "憂鬱症" },
  { code: "G20", desc: "帕金森氏症" },
  { code: "E03", desc: "甲狀腺機能低下" },
  { code: "M05", desc: "類風濕性關節炎" },
] as const;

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

// ---------- Risk ----------

type RiskResult = {
  risk: number;
  tier: "high" | "medium" | "low";
  score_id?: number;
  drivers: Array<{ feature: string; label: string; contribution: number }>;
  created_at?: string | null;
};

type HistoryEntry = {
  score_id: number;
  risk_score: number;
  tier: "high" | "medium" | "low";
  sensitivity: number;
  drivers: Array<{ feature: string; label: string; contribution: number }>;
  created_at: string | null;
};

const RISK_TIER_CLS: Record<string, string> = {
  high: "bg-red-100 text-red-700 border-red-200",
  medium: "bg-amber-100 text-amber-700 border-amber-200",
  low: "bg-emerald-100 text-emerald-700 border-emerald-200",
};
const RISK_TIER_LABEL: Record<string, string> = {
  high: "高風險", medium: "中風險", low: "低風險",
};

function buildRiskRadarData(vals: Record<string, number>) {
  const util = Math.min(
    ((Math.min(vals.ERTOTY1 / 8, 1) +
      Math.min(vals.OBTOTVY1 / 20, 1) +
      Math.min(vals.RXTOTY1 / 25, 1) +
      Math.min(vals.TOTEXPY1 / 20000, 1)) / 4) * 100, 100,
  );
  const burden = Math.min(((vals.N_CHRONIC ?? 0) / 6) * 100, 100);
  const inscoRisk = vals.INSCOVY1 === 3 ? 1 : vals.INSCOVY1 === 2 ? 0.5 : 0;
  const socio = Math.min((((5 - vals.POVCATY1) / 4 + inscoRisk) / 2) * 100, 100);
  const demo = Math.min((vals.AGEY1X / 80) * 100, 100);
  const health = Math.min(((vals.RTHLTH1 - 1) / 4) * 100, 100);
  return [
    { axis: "就醫強度", value: Math.round(util) },
    { axis: "慢性病負擔", value: Math.round(burden) },
    { axis: "社經因素", value: Math.round(socio) },
    { axis: "人口特徵", value: Math.round(demo) },
    { axis: "自評健康", value: Math.round(health) },
  ];
}

function RiskTab({ patientId, dob }: { patientId: string; dob?: string | null }) {
  const age = calcAge(dob);

  const [sex, setSex] = React.useState("2");
  const [insco, setInsco] = React.useState("1");
  const [povcat, setPovcat] = React.useState("4");
  const [rthlth, setRthlth] = React.useState("3");
  const [ertoty, setErtoty] = React.useState("0");
  const [obtotv, setObtotv] = React.useState("2");
  const [rxtoty, setRxtoty] = React.useState("4");
  const [totexp, setTotexp] = React.useState("2000");
  const [sensitivity, setSensitivity] = React.useState("0.80");
  const [chronic, setChronic] = React.useState({
    HIBPDXY1: false, DIABDXY1: false, ASTHDXY1: false,
    CHDDXY1: false, STRKDXY1: false, EMPHDXY1: false,
  });

  const [submitting, setSubmitting] = React.useState(false);
  const [submitError, setSubmitError] = React.useState<string | null>(null);
  const [result, setResult] = React.useState<RiskResult | null>(null);

  const [history, setHistory] = React.useState<HistoryEntry[]>([]);
  const [histLoading, setHistLoading] = React.useState(true);
  const [histError, setHistError] = React.useState<string | null>(null);

  // What-if simulator state
  const [whatIfEr, setWhatIfEr] = React.useState("");
  const [whatIfRx, setWhatIfRx] = React.useState("");
  const [simResult, setSimResult] = React.useState<{ risk: number; tier: string } | null>(null);
  const [simulating, setSimulating] = React.useState(false);

  const fetchHistory = React.useCallback(async () => {
    setHistLoading(true);
    try {
      const res = await fetch(`/api/proxy/patients/${patientId}/risk?limit=10`, {
        cache: "no-store",
      });
      if (!res.ok) { setHistError(await readError(res)); return; }
      const data = (await res.json()) as HistoryEntry[];
      setHistory(Array.isArray(data) ? data : []);
      setHistError(null);
    } catch {
      setHistError("無法載入歷史評估記錄。");
    } finally {
      setHistLoading(false);
    }
  }, [patientId]);

  React.useEffect(() => { void fetchHistory(); }, [fetchHistory]);

  function buildValues(): Record<string, number> {
    const n = Object.values(chronic).filter(Boolean).length;
    return {
      AGEY1X: age ?? 50,
      SEX: Number(sex),
      INSCOVY1: Number(insco),
      POVCATY1: Number(povcat),
      RTHLTH1: Number(rthlth),
      ERTOTY1: Number(ertoty),
      OBTOTVY1: Number(obtotv),
      RXTOTY1: Number(rxtoty),
      TOTEXPY1: Number(totexp),
      N_CHRONIC: n,
      HIBPDXY1: chronic.HIBPDXY1 ? 1 : 0,
      DIABDXY1: chronic.DIABDXY1 ? 1 : 0,
      ASTHDXY1: chronic.ASTHDXY1 ? 1 : 0,
      CHDDXY1: chronic.CHDDXY1 ? 1 : 0,
      STRKDXY1: chronic.STRKDXY1 ? 1 : 0,
      EMPHDXY1: chronic.EMPHDXY1 ? 1 : 0,
    };
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await fetch(`/api/proxy/patients/${patientId}/risk`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ values: buildValues(), sensitivity: Number(sensitivity) }),
      });
      if (!res.ok) { setSubmitError(await readError(res)); return; }
      const data = (await res.json()) as RiskResult;
      setResult(data);
      setWhatIfEr(ertoty);
      setWhatIfRx(rxtoty);
      setSimResult(null);
      void fetchHistory();
    } catch {
      setSubmitError("網路錯誤，請稍後再試。");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSimulate() {
    if (!result) return;
    setSimulating(true);
    setSimResult(null);
    try {
      const base = buildValues();
      const modified = {
        ...base,
        ERTOTY1: whatIfEr !== "" ? Number(whatIfEr) : base.ERTOTY1,
        RXTOTY1: whatIfRx !== "" ? Number(whatIfRx) : base.RXTOTY1,
      };
      const res = await fetch("/api/proxy/risk/score", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ values: modified, sensitivity: Number(sensitivity) }),
      });
      if (!res.ok) return;
      const data = (await res.json()) as { risk: number; tier: string };
      setSimResult(data);
    } catch {
      // non-critical
    } finally {
      setSimulating(false);
    }
  }

  const selectCls =
    "w-full rounded-xl border border-border bg-white px-3 py-2 text-sm shadow-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/10 disabled:opacity-50";

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
        <strong>注意：</strong>年齡自動帶入，其餘欄位需手動填寫。模型以美國 MEPS Panel 27 資料訓練（n=3,406，AUC=0.751），評估結果僅供輔助參考，不構成臨床診斷依據。
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>評估輸入</CardTitle></CardHeader>
          <CardContent>
            {age === null && (
              <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
                此個案尚未設定出生日期，年齡無法自動帶入（預設 50 歲）。
              </div>
            )}
            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <label className="col-span-2 block sm:col-span-1">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">年齡（自動帶入）</span>
                  <input
                    type="number"
                    value={age ?? 50}
                    readOnly
                    className="w-full rounded-xl border border-border bg-muted px-3 py-2 text-sm text-muted-foreground"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">性別</span>
                  <select value={sex} onChange={(e) => setSex(e.target.value)} className={selectCls}>
                    <option value="1">男</option>
                    <option value="2">女</option>
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">有健保</span>
                  <select value={insco} onChange={(e) => setInsco(e.target.value)} className={selectCls}>
                    <option value="1">有</option>
                    <option value="2">無</option>
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">貧窮分類（POVCAT）</span>
                  <select value={povcat} onChange={(e) => setPovcat(e.target.value)} className={selectCls}>
                    <option value="1">貧窮</option>
                    <option value="2">近貧窮</option>
                    <option value="3">低收入</option>
                    <option value="4">中低收入</option>
                    <option value="5">中高收入</option>
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">自評健康狀況</span>
                  <select value={rthlth} onChange={(e) => setRthlth(e.target.value)} className={selectCls}>
                    <option value="1">極佳</option>
                    <option value="2">很好</option>
                    <option value="3">好</option>
                    <option value="4">普通</option>
                    <option value="5">差</option>
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">急診次數（年）</span>
                  <input type="number" min="0" value={ertoty} onChange={(e) => setErtoty(e.target.value)} className="input-base" />
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">門診次數（年）</span>
                  <input type="number" min="0" value={obtotv} onChange={(e) => setObtotv(e.target.value)} className="input-base" />
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">處方箋次（年）</span>
                  <input type="number" min="0" value={rxtoty} onChange={(e) => setRxtoty(e.target.value)} className="input-base" />
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold text-muted-foreground">醫療支出（美元/年）</span>
                  <input type="number" min="0" value={totexp} onChange={(e) => setTotexp(e.target.value)} className="input-base" />
                </label>
              </div>

              <div>
                <span className="mb-2 block text-xs font-semibold text-muted-foreground">慢性病診斷</span>
                <div className="grid grid-cols-2 gap-2">
                  {(
                    [
                      ["HIBPDXY1", "高血壓"],
                      ["DIABDXY1", "糖尿病"],
                      ["ASTHDXY1", "氣喘"],
                      ["CHDDXY1", "冠心病"],
                      ["STRKDXY1", "中風"],
                      ["EMPHDXY1", "肺氣腫"],
                    ] as const
                  ).map(([key, label]) => (
                    <label key={key} className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={chronic[key]}
                        onChange={(e) =>
                          setChronic((p) => ({ ...p, [key]: e.target.checked }))
                        }
                        className="h-4 w-4 rounded border-border accent-primary"
                      />
                      {label}
                    </label>
                  ))}
                </div>
              </div>

              <div>
                <span className="mb-1 block text-xs font-semibold text-muted-foreground">靈敏度設定</span>
                <select value={sensitivity} onChange={(e) => setSensitivity(e.target.value)} className={selectCls}>
                  <option value="0.90">90%（廣篩查）</option>
                  <option value="0.80">80%（預設）</option>
                  <option value="0.70">70%（平衡）</option>
                  <option value="0.50">50%（精準篩查）</option>
                </select>
              </div>

              {submitError && <InlineError message={submitError} />}

              <Button type="submit" disabled={submitting} className="w-full">
                {submitting ? "計算中…" : "計算風險並儲存"}
              </Button>
            </form>
          </CardContent>
        </Card>

        {result ? (
          <Card>
            <CardHeader><CardTitle>評估結果</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center gap-3">
                <span className={`rounded-full border px-3 py-1 text-sm font-bold ${RISK_TIER_CLS[result.tier] ?? ""}`}>
                  {RISK_TIER_LABEL[result.tier] ?? result.tier}
                </span>
                <span className="font-mono text-2xl font-bold text-foreground">
                  {(result.risk * 100).toFixed(1)}%
                </span>
              </div>

              {/* Radar chart */}
              <div>
                <div className="mb-1 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  風險輪廓
                </div>
                <ResponsiveContainer width="100%" height={200}>
                  <RadarChart data={buildRiskRadarData(buildValues())} margin={{ top: 10, right: 20, bottom: 10, left: 20 }}>
                    <PolarGrid />
                    <PolarAngleAxis dataKey="axis" tick={{ fontSize: 11 }} />
                    <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                    <Radar dataKey="value" stroke="#2563eb" fill="#2563eb" fillOpacity={0.25} />
                    <ChartTooltip formatter={(v: unknown) => [`${String(v)}`, "分數"]} />
                  </RadarChart>
                </ResponsiveContainer>
              </div>

              {result.drivers.length > 0 && (
                <div>
                  <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    主要影響因子
                  </div>
                  <ul className="space-y-1">
                    {result.drivers.slice(0, 5).map((d) => (
                      <li key={d.feature} className="flex items-center justify-between text-sm">
                        <span className="text-foreground">{d.label}</span>
                        <span className={`font-mono text-xs ${d.contribution >= 0 ? "text-red-600" : "text-emerald-600"}`}>
                          {d.contribution >= 0 ? "+" : ""}{(d.contribution * 100).toFixed(1)}%
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardContent className="flex flex-col items-center justify-center gap-2 py-16 text-center text-muted-foreground">
              <BarChart3 className="h-8 w-8 opacity-30" />
              <div className="text-sm">填寫左側資料後按下計算</div>
            </CardContent>
          </Card>
        )}
      </div>

      {/* What-if simulator */}
      {result && (
        <Card>
          <CardHeader>
            <CardTitle>介入效果模擬</CardTitle>
            <p className="text-xs text-muted-foreground">
              使用相同模型重新計算，只改變急診次數與處方箋次（這兩項在 MEPS 模型中貢獻係數最高且臨床上可介入），其餘欄位保持不變。結果不計入評估歷史記錄。
            </p>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-muted-foreground">
                  急診次數（原：{ertoty} 次）
                </span>
                <input
                  type="number"
                  min="0"
                  value={whatIfEr}
                  onChange={(e) => { setWhatIfEr(e.target.value); setSimResult(null); }}
                  placeholder={ertoty}
                  className="input-base"
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-muted-foreground">
                  處方箋次（原：{rxtoty} 次）
                </span>
                <input
                  type="number"
                  min="0"
                  value={whatIfRx}
                  onChange={(e) => { setWhatIfRx(e.target.value); setSimResult(null); }}
                  placeholder={rxtoty}
                  className="input-base"
                />
              </label>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-4">
              <Button variant="outline" onClick={() => void handleSimulate()} disabled={simulating}>
                {simulating ? "模擬中…" : "模擬介入效果"}
              </Button>
              {simResult && (() => {
                const delta = simResult.risk - result.risk;
                return (
                  <div className="flex items-center gap-3 text-sm">
                    <span>
                      模擬風險：<strong className="font-mono">{(simResult.risk * 100).toFixed(1)}%</strong>
                    </span>
                    <span className={`font-semibold ${delta > 0.001 ? "text-red-600" : delta < -0.001 ? "text-emerald-600" : "text-muted-foreground"}`}>
                      {delta > 0.001 ? `▲ +${(delta * 100).toFixed(1)}%` : delta < -0.001 ? `▼ ${(delta * 100).toFixed(1)}%` : "= 無變化"}
                    </span>
                    <span className={`rounded-full border px-2 py-0.5 text-xs font-semibold ${RISK_TIER_CLS[simResult.tier] ?? ""}`}>
                      {RISK_TIER_LABEL[simResult.tier] ?? simResult.tier}
                    </span>
                  </div>
                );
              })()}
            </div>
          </CardContent>
        </Card>
      )}

      {/* History with trend chart */}
      <Card>
        <CardHeader><CardTitle>歷史評估記錄</CardTitle></CardHeader>
        <CardContent>
          {histLoading ? (
            <p className="text-sm text-muted-foreground">載入中…</p>
          ) : histError ? (
            <InlineError message={histError} />
          ) : history.length === 0 ? (
            <p className="text-sm text-muted-foreground">尚無評估記錄。</p>
          ) : (
            <div className="space-y-4">
              {history.length >= 2 && (() => {
                const chartData = [...history]
                  .filter((h) => h.created_at)
                  .reverse()
                  .map((h) => ({
                    date: fmtDateOnly(h.created_at),
                    risk: Math.round(h.risk_score * 1000) / 10,
                  }));
                const maxRisk = Math.max(...chartData.map((d) => d.risk));
                return (
                  <div>
                    <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      風險趨勢
                    </div>
                    <ResponsiveContainer width="100%" height={160}>
                      <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                        <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                        <YAxis domain={[0, (dataMax: number) => Math.ceil((dataMax * 1.3) / 5) * 5]} tick={{ fontSize: 11 }} tickFormatter={(v: number) => `${v}%`} />
                        <ChartTooltip formatter={(v: unknown) => [`${String(v)}%`, "風險率"]} />
                        <Line type="monotone" dataKey="risk" stroke="#2563eb" strokeWidth={2} dot={{ fill: "#2563eb", r: 4 }} activeDot={{ r: 6 }} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                );
              })()}

              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      <th className="pb-2 pr-4">日期</th>
                      <th className="pb-2 pr-4">分層</th>
                      <th className="pb-2 pr-4">風險率</th>
                      <th className="pb-2">靈敏度</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {history.map((h) => (
                      <tr key={h.score_id}>
                        <td className="py-2 pr-4 text-muted-foreground">{formatDate(h.created_at)}</td>
                        <td className="py-2 pr-4">
                          <span className={`rounded-full border px-2 py-0.5 text-xs font-semibold ${RISK_TIER_CLS[h.tier] ?? ""}`}>
                            {RISK_TIER_LABEL[h.tier] ?? h.tier}
                          </span>
                        </td>
                        <td className="py-2 pr-4 font-mono">{(h.risk_score * 100).toFixed(1)}%</td>
                        <td className="py-2 text-muted-foreground">{(h.sensitivity * 100).toFixed(0)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

// ---------- Diagnoses ----------

const DX_TYPE_STYLE: Record<string, string> = {
  active: "bg-green-50 text-green-700 border-green-200",
  resolved: "bg-gray-50 text-gray-500 border-gray-200",
  suspected: "bg-yellow-50 text-yellow-700 border-yellow-200",
  history: "bg-purple-50 text-purple-700 border-purple-200",
};

const DX_TYPE_LABEL: Record<string, string> = {
  active: "活躍",
  resolved: "已緩解",
  suspected: "疑似",
  history: "病史",
};

function DiagnosesTab({ patientId }: { patientId: string }) {
  const [diagnoses, setDiagnoses] = React.useState<DiagnosisRow[]>([]);
  const [dxLoading, setDxLoading] = React.useState(false);
  const [dxError, setDxError] = React.useState("");
  const [actionError, setActionError] = React.useState("");

  // New diagnosis form
  const [icdSearch, setIcdSearch] = React.useState("");
  const [newDxCode, setNewDxCode] = React.useState("");
  const [newDxDesc, setNewDxDesc] = React.useState("");
  const [newDxType, setNewDxType] = React.useState("active");
  const [newDxOnset, setNewDxOnset] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [submitError, setSubmitError] = React.useState("");

  const fetchDiagnoses = React.useCallback(async () => {
    setDxLoading(true);
    setDxError("");
    try {
      setDiagnoses(await listDiagnoses(patientId));
    } catch (e) {
      setDxError(e instanceof Error ? e.message : String(e));
    } finally {
      setDxLoading(false);
    }
  }, [patientId]);

  React.useEffect(() => {
    void fetchDiagnoses();
  }, [fetchDiagnoses]);

  async function handleMarkResolved(dxId: number) {
    setActionError("");
    try {
      await updateDiagnosis(patientId, dxId, {
        dx_type: "resolved",
        resolved_date: new Date().toISOString().split("T")[0],
      });
      await fetchDiagnoses();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleDelete(dxId: number) {
    if (!window.confirm("確定要刪除此診斷？此操作無法復原。")) return;
    setActionError("");
    try {
      await deleteDiagnosis(patientId, dxId);
      await fetchDiagnoses();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    if (!newDxCode.trim()) { setSubmitError("ICD碼不可為空。"); return; }
    if (!newDxDesc.trim()) { setSubmitError("疾病名稱不可為空。"); return; }
    setSubmitting(true);
    setSubmitError("");
    try {
      await createDiagnosis(patientId, {
        icd10_code: newDxCode.trim(),
        icd10_desc: newDxDesc.trim(),
        dx_type: newDxType,
        onset_date: newDxOnset.trim() || null,
      });
      setNewDxCode("");
      setNewDxDesc("");
      setNewDxType("active");
      setNewDxOnset("");
      await fetchDiagnoses();
    } catch (e) {
      setSubmitError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  }

  const selectCls =
    "w-full rounded-xl border border-border bg-white px-3 py-2 text-sm shadow-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/10 disabled:opacity-50";

  return (
    <div className="space-y-4">
      {/* Diagnoses table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Stethoscope className="h-4 w-4" />
            診斷清單
          </CardTitle>
        </CardHeader>
        <CardContent>
          {dxLoading ? (
            <p className="text-sm text-muted-foreground">載入診斷記錄…</p>
          ) : dxError ? (
            <InlineError message={dxError} />
          ) : diagnoses.length === 0 ? (
            <EmptyCard
              icon={<Stethoscope className="h-5 w-5" />}
              title="尚無診斷記錄"
              description="此個案目前沒有任何 ICD-10 診斷記錄。"
            />
          ) : (
            <>
              {actionError && <InlineError message={actionError} />}
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      <th className="pb-2 pr-4">ICD碼</th>
                      <th className="pb-2 pr-4">疾病名稱</th>
                      <th className="pb-2 pr-4">狀態</th>
                      <th className="pb-2 pr-4">確診日期</th>
                      <th className="pb-2">操作</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {diagnoses.map((dx) => (
                      <tr key={dx.dx_id}>
                        <td className="py-2 pr-4 font-mono font-semibold text-foreground">
                          {dx.icd10_code}
                        </td>
                        <td className="py-2 pr-4 text-foreground">{dx.icd10_desc}</td>
                        <td className="py-2 pr-4">
                          <span
                            className={`inline-block rounded-full border px-2 py-0.5 text-xs font-semibold ${DX_TYPE_STYLE[dx.dx_type] ?? "bg-muted text-muted-foreground border-border"}`}
                          >
                            {DX_TYPE_LABEL[dx.dx_type] ?? dx.dx_type}
                          </span>
                        </td>
                        <td className="py-2 pr-4 text-muted-foreground">
                          {dx.onset_date ? fmtDateOnly(dx.onset_date) : "—"}
                        </td>
                        <td className="py-2">
                          <div className="flex items-center gap-1">
                            {(dx.dx_type === "active" || dx.dx_type === "suspected") && (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => void handleMarkResolved(dx.dx_id)}
                              >
                                標記緩解
                              </Button>
                            )}
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => void handleDelete(dx.dx_id)}
                              className="text-red-600 hover:bg-red-50 hover:text-red-700"
                            >
                              刪除
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Add new diagnosis */}
      <Card>
        <CardHeader>
          <CardTitle>新增診斷</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleAdd(e)} className="space-y-4">
            {submitError && <InlineError message={submitError} />}

            <label className="block">
              <span className="mb-1 block text-xs font-semibold text-muted-foreground">常用 ICD-10 快選</span>
              <input
                type="text"
                value={icdSearch}
                onChange={(e) => setIcdSearch(e.target.value)}
                placeholder="輸入關鍵字篩選（例：糖尿病、I10）…"
                className="input-base mb-1.5"
                disabled={submitting}
              />
              <select
                className={selectCls}
                value=""
                onChange={(e) => {
                  const found = COMMON_ICD10.find((x) => x.code === e.target.value);
                  if (found) {
                    setNewDxCode(found.code);
                    setNewDxDesc(found.desc);
                    setIcdSearch("");
                  }
                }}
              >
                <option value="">--- 選擇（{COMMON_ICD10.filter(x =>
                  !icdSearch.trim() ||
                  x.code.toLowerCase().includes(icdSearch.toLowerCase()) ||
                  x.desc.includes(icdSearch)
                ).length} 筆）---</option>
                {COMMON_ICD10.filter(x =>
                  !icdSearch.trim() ||
                  x.code.toLowerCase().includes(icdSearch.toLowerCase()) ||
                  x.desc.includes(icdSearch)
                ).map((item) => (
                  <option key={item.code} value={item.code}>
                    {item.code} — {item.desc}
                  </option>
                ))}
              </select>
            </label>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-muted-foreground">
                  ICD碼 <span className="text-red-500">*</span>
                </span>
                <input
                  type="text"
                  value={newDxCode}
                  onChange={(e) => setNewDxCode(e.target.value)}
                  placeholder="例：E11"
                  className="input-base"
                  disabled={submitting}
                  required
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-muted-foreground">
                  疾病名稱 <span className="text-red-500">*</span>
                </span>
                <input
                  type="text"
                  value={newDxDesc}
                  onChange={(e) => setNewDxDesc(e.target.value)}
                  placeholder="例：第2型糖尿病"
                  className="input-base"
                  disabled={submitting}
                  required
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-muted-foreground">確診日期（選填）</span>
                <input
                  type="date"
                  value={newDxOnset}
                  onChange={(e) => setNewDxOnset(e.target.value)}
                  className="input-base"
                  disabled={submitting}
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-muted-foreground">狀態</span>
                <select
                  value={newDxType}
                  onChange={(e) => setNewDxType(e.target.value)}
                  className={selectCls}
                  disabled={submitting}
                >
                  <option value="active">活躍</option>
                  <option value="suspected">疑似</option>
                  <option value="history">病史</option>
                </select>
              </label>
            </div>

            <div className="flex justify-end">
              <Button type="submit" disabled={submitting}>
                {submitting ? "新增中…" : "新增診斷"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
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

