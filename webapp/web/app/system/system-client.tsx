"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { ChevronDown, ChevronRight, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

/** Any row shape the backend may return — treat every field as optional. */
export interface ActivityRow {
  action_id?: number | string | null;
  actor?: string | null;
  kind?: string | null;
  status?: string | null;
  target?: string | null;
  payload?: unknown;
  created_at?: string | null;
  finished_at?: string | null;
  // extras the current backend exposes:
  patient_name?: string | null;
  patient_no?: string | null;
  severity?: string | null;
  model?: string | null;
  plan?: unknown;
  trace?: unknown;
  final_summary?: string | null;
  alert_summary?: string | null;
  [key: string]: unknown;
}

/* ------------------------- helpers ------------------------- */

function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

import { formatDateTime } from "@/lib/format";
function formatAbsolute(d: Date | null): string {
  return d ? formatDateTime(d.toISOString()) : "—";
}

function formatRelative(d: Date | null): string {
  if (!d) return "—";
  const now = Date.now();
  const diff = Math.max(0, now - d.getTime());
  const sec = Math.floor(diff / 1000);
  if (sec < 10) return "剛剛";
  if (sec < 60) return `${sec} 秒前`;
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min} 分鐘前`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr} 小時前`;
  const day = Math.floor(hr / 24);
  if (day < 30) return `${day} 天前`;
  const month = Math.floor(day / 30);
  if (month < 12) return `${month} 個月前`;
  return `${Math.floor(month / 12)} 年前`;
}

function StatusBadge({ status }: { status: string | null | undefined }) {
  const s = (status ?? "").toLowerCase();
  const label = status ?? "—";

  if (s === "success" || s === "completed" || s === "done" || s === "ok") {
    return <Badge variant="done">{label}</Badge>;
  }
  if (s === "running" || s === "pending" || s === "in_progress") {
    return <Badge variant="navy">{label}</Badge>;
  }
  if (s === "error" || s === "failed" || s === "fail") {
    return (
      <Badge className="bg-red-500 text-white" variant="default">
        {label}
      </Badge>
    );
  }
  return <Badge variant="outline">{label}</Badge>;
}

function prettyJson(value: unknown): string {
  if (value == null) return "—";
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
      try {
        return JSON.stringify(JSON.parse(trimmed), null, 2);
      } catch {
        return value;
      }
    }
    return value;
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function describeTarget(row: ActivityRow): string {
  if (row.target) return String(row.target);
  const parts: string[] = [];
  if (row.patient_name) parts.push(String(row.patient_name));
  if (row.patient_no) parts.push(`#${row.patient_no}`);
  if (parts.length === 0 && row.alert_summary) {
    return String(row.alert_summary);
  }
  return parts.join(" ") || "—";
}

function describeKind(row: ActivityRow): string {
  if (row.kind) return String(row.kind);
  if (row.severity) return `alert · ${row.severity}`;
  return "agent_action";
}

function describeActor(row: ActivityRow): string {
  if (row.actor) return String(row.actor);
  if (row.model) return String(row.model);
  return "—";
}

function buildPayloadView(row: ActivityRow): unknown {
  if (row.payload !== undefined && row.payload !== null) return row.payload;
  // fall back to assembling a useful blob from legacy AgentAction shape.
  const blob: Record<string, unknown> = {};
  if (row.plan !== undefined && row.plan !== null) blob.plan = row.plan;
  if (row.trace !== undefined && row.trace !== null) blob.trace = row.trace;
  if (row.final_summary) blob.final_summary = row.final_summary;
  if (row.alert_summary) blob.alert_summary = row.alert_summary;
  if (row.model) blob.model = row.model;
  if (row.severity) blob.severity = row.severity;
  return Object.keys(blob).length > 0 ? blob : null;
}

/* ------------------------- Refresh button ------------------------- */

export function RefreshButton() {
  const router = useRouter();
  const [spinning, setSpinning] = React.useState(false);
  return (
    <Button
      variant="outline"
      size="sm"
      onClick={() => {
        setSpinning(true);
        router.refresh();
        window.setTimeout(() => setSpinning(false), 800);
      }}
    >
      <RefreshCw
        className={`h-3.5 w-3.5 ${spinning ? "animate-spin" : ""}`}
      />
      重新整理
    </Button>
  );
}

/* ------------------------- Activity timeline ------------------------- */

export function ActivityTimeline({
  items,
  maxRows = 50,
}: {
  items: ActivityRow[];
  maxRows?: number;
}) {
  const rows = items.slice(0, maxRows);
  const [expanded, setExpanded] = React.useState<Set<string>>(new Set());

  function rowKey(r: ActivityRow, i: number): string {
    return r.action_id != null ? String(r.action_id) : `idx-${i}`;
  }

  function toggle(key: string) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  if (rows.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border bg-white px-6 py-10 text-center text-sm text-muted-foreground">
        尚無代理活動紀錄。
      </div>
    );
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-8" />
          <TableHead>時間</TableHead>
          <TableHead>類型</TableHead>
          <TableHead>執行者</TableHead>
          <TableHead>目標</TableHead>
          <TableHead>狀態</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r, i) => {
          const key = rowKey(r, i);
          const open = expanded.has(key);
          const created = parseDate(r.created_at);
          const payload = buildPayloadView(r);
          return (
            <React.Fragment key={key}>
              <TableRow
                className="cursor-pointer"
                onClick={() => toggle(key)}
              >
                <TableCell className="text-muted-foreground">
                  {open ? (
                    <ChevronDown className="h-4 w-4" />
                  ) : (
                    <ChevronRight className="h-4 w-4" />
                  )}
                </TableCell>
                <TableCell
                  className="whitespace-nowrap text-xs"
                  title={formatAbsolute(created)}
                >
                  <div
                    className="font-semibold text-foreground"
                    suppressHydrationWarning
                  >
                    {formatRelative(created)}
                  </div>
                  <div className="text-[10px] text-muted-foreground">
                    {formatAbsolute(created)}
                  </div>
                </TableCell>
                <TableCell className="text-sm font-medium">
                  {describeKind(r)}
                </TableCell>
                <TableCell className="text-sm text-muted-foreground">
                  {describeActor(r)}
                </TableCell>
                <TableCell className="max-w-[320px] truncate text-sm">
                  {describeTarget(r)}
                </TableCell>
                <TableCell>
                  <StatusBadge status={r.status} />
                </TableCell>
              </TableRow>
              {open && (
                <TableRow className="bg-slate-50/60 hover:bg-slate-50/60">
                  <TableCell />
                  <TableCell colSpan={5} className="py-3">
                    <div className="grid grid-cols-1 gap-3 text-xs md:grid-cols-2">
                      <Field label="action_id" value={String(r.action_id ?? "—")} />
                      <Field
                        label="finished_at"
                        value={formatAbsolute(parseDate(r.finished_at))}
                      />
                    </div>
                    <div className="mt-3">
                      <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                        payload
                      </div>
                      <pre className="max-h-64 overflow-auto rounded-lg border border-border bg-white p-3 text-[11px] leading-relaxed text-foreground">
                        {prettyJson(payload)}
                      </pre>
                    </div>
                  </TableCell>
                </TableRow>
              )}
            </React.Fragment>
          );
        })}
      </TableBody>
    </Table>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {label}
      </div>
      <div className="text-foreground">{value}</div>
    </div>
  );
}

