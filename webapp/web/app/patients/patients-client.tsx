"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { Phone, Search, UserPlus, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

type StatusFilter = "all" | "active" | "inactive";
type TierFilter = "all" | "high" | "medium" | "low" | "unassessed";

const TIER_LABEL: Record<string, string> = {
  high: "高風險", medium: "中風險", low: "低風險", unassessed: "未評估",
};
const TIER_CLASS: Record<string, string> = {
  high: "border-red-300 bg-red-50 text-red-700",
  medium: "border-amber-300 bg-amber-50 text-amber-700",
  low: "border-emerald-300 bg-emerald-50 text-emerald-700",
  unassessed: "border-gray-200 bg-gray-50 text-gray-500",
};

interface Patient {
  patient_id: number;
  patient_no: string;
  name: string;
  dob?: string | null;
  id_last4?: string | null;
  phone?: string | null;
  is_active: boolean;
  assigned_user_id?: number | null;
  assigned_display_name?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  alert_count?: number | null;
  risk_tier?: string | null;
}

export function PatientsClient({
  patients,
  initialQ,
  initialStatus,
  initialTier = "all",
  canCreate,
}: {
  patients: Patient[];
  initialQ: string;
  initialStatus: StatusFilter;
  initialTier?: TierFilter;
  canCreate: boolean;
}) {
  const router = useRouter();
  const [q, setQ] = useState(initialQ);
  const [status, setStatus] = useState<StatusFilter>(initialStatus);
  const [tier, setTier] = useState<TierFilter>(initialTier);
  const [isPending, startTransition] = useTransition();
  const [createOpen, setCreateOpen] = useState(false);

  function pushFilters(newQ: string, newStatus: StatusFilter, newTier: TierFilter) {
    const params = new URLSearchParams();
    const trimmed = newQ.trim();
    if (trimmed) params.set("q", trimmed);
    if (newStatus !== "all") params.set("status", newStatus);
    if (newTier !== "all") params.set("tier", newTier);
    const qs = params.toString();
    startTransition(() => {
      router.push(qs ? `/patients?${qs}` : "/patients");
    });
  }

  function submitFilters(e: React.FormEvent) {
    e.preventDefault();
    pushFilters(q, status, tier);
  }

  function selectTier(t: TierFilter) {
    const next = tier === t ? "all" : t;
    setTier(next);
    pushFilters(q, status, next);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col items-stretch gap-3 md:flex-row md:items-center md:justify-between">
        <form
          onSubmit={submitFilters}
          className="flex flex-1 flex-col gap-2 sm:flex-row sm:items-center"
        >
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="搜尋病歷號 / 姓名 / 電話"
              className="pl-9"
            />
          </div>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as StatusFilter)}
            className="h-11 rounded-xl border border-border bg-white px-3 text-sm shadow-sm outline-none transition-all focus:border-primary focus:ring-4 focus:ring-primary/10"
          >
            <option value="all">全部狀態</option>
            <option value="active">在院 / 啟用</option>
            <option value="inactive">停用</option>
          </select>
          <Button type="submit" variant="outline" disabled={isPending}>
            <Search className="h-4 w-4" />
            {isPending ? "搜尋中…" : "搜尋"}
          </Button>
        </form>

        {canCreate && (
          <Button onClick={() => setCreateOpen(true)}>
            <UserPlus className="h-4 w-4" />
            新增病患
          </Button>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        {(["high", "medium", "low", "unassessed"] as TierFilter[]).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => selectTier(t)}
            className={`rounded-full border px-3 py-1 text-xs font-semibold transition-all ${
              tier === t
                ? TIER_CLASS[t] + " ring-2 ring-offset-1 ring-current"
                : "border-gray-200 bg-white text-gray-500 hover:border-gray-300"
            }`}
          >
            {TIER_LABEL[t]}
          </button>
        ))}
        {tier !== "all" && (
          <button
            type="button"
            onClick={() => selectTier("all")}
            className="rounded-full border border-gray-200 bg-white px-3 py-1 text-xs text-gray-400 hover:text-gray-600"
          >
            清除篩選
          </button>
        )}
      </div>

      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <span>共 {patients.length} 位病患</span>
        {(initialQ || initialStatus !== "all" || initialTier !== "all") && (
          <span className="italic">
            篩選中
            {initialQ ? ` · 關鍵字「${initialQ}」` : ""}
            {initialStatus !== "all"
              ? ` · ${initialStatus === "active" ? "啟用" : "停用"}`
              : ""}
            {initialTier !== "all" ? ` · ${TIER_LABEL[initialTier] ?? initialTier}` : ""}
          </span>
        )}
      </div>

      {patients.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center gap-2 p-10 text-center text-muted-foreground">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-muted">
              <Users className="h-5 w-5" />
            </div>
            <p className="text-sm font-medium text-foreground">
              找不到符合條件的病患
            </p>
            <p className="text-xs">請調整搜尋關鍵字或狀態篩選後再試一次。</p>
          </CardContent>
        </Card>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>病歷號</TableHead>
              <TableHead>姓名</TableHead>
              <TableHead>電話</TableHead>
              <TableHead>住院風險</TableHead>
              <TableHead>負責人</TableHead>
              <TableHead>狀態</TableHead>
              <TableHead className="text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {patients.map((p) => {
              const rt = p.risk_tier ?? "unassessed";
              return (
              <TableRow key={p.patient_id}>
                <TableCell className="font-mono text-xs">
                  {p.patient_no}
                </TableCell>
                <TableCell className="font-medium">{p.name}</TableCell>
                <TableCell>
                  {p.phone ? (
                    <span className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
                      <Phone className="h-3.5 w-3.5" />
                      {p.phone}
                    </span>
                  ) : (
                    <span className="text-xs text-muted-foreground/70">—</span>
                  )}
                </TableCell>
                <TableCell>
                  <span className={`inline-block rounded-full border px-2 py-0.5 text-xs font-semibold ${TIER_CLASS[rt] ?? TIER_CLASS.unassessed}`}>
                    {TIER_LABEL[rt] ?? rt}
                  </span>
                </TableCell>
                <TableCell>
                  {p.assigned_display_name ? (
                    <span className="text-sm">{p.assigned_display_name}</span>
                  ) : (
                    <span className="text-xs text-muted-foreground/70">
                      未指派
                    </span>
                  )}
                </TableCell>
                <TableCell>
                  {p.is_active ? (
                    <Badge variant="done">啟用</Badge>
                  ) : (
                    <Badge variant="outline">停用</Badge>
                  )}
                </TableCell>
                <TableCell className="text-right">
                  <Link
                    href={`/patients/${p.patient_id}`}
                    className="text-sm font-semibold text-navy-600 hover:underline"
                  >
                    檢視
                  </Link>
                </TableCell>
              </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}

      {canCreate && (
        <CreatePatientDialog
          open={createOpen}
          onOpenChange={setCreateOpen}
          onCreated={() => {
            setCreateOpen(false);
            router.refresh();
          }}
        />
      )}
    </div>
  );
}

function CreatePatientDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  onCreated: () => void;
}) {
  const [patientNo, setPatientNo] = useState("");
  const [name, setName] = useState("");
  const [dob, setDob] = useState("");
  const [idLast4, setIdLast4] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  function reset() {
    setPatientNo("");
    setName("");
    setDob("");
    setIdLast4("");
    setPhone("");
    setError(null);
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!patientNo.trim() || !name.trim()) {
      setError("病歷號與姓名為必填");
      return;
    }
    setSubmitting(true);
    try {
      const body: Record<string, string> = {
        patient_no: patientNo.trim(),
        name: name.trim(),
      };
      if (dob.trim()) body.dob = dob.trim();
      if (idLast4.trim()) body.id_last4 = idLast4.trim();
      if (phone.trim()) body.phone = phone.trim();

      const res = await fetch("/api/proxy/patients", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        const msg =
          data?.detail ?? data?.error ?? `建立失敗（HTTP ${res.status}）`;
        setError(typeof msg === "string" ? msg : "建立失敗");
        return;
      }
      reset();
      onCreated();
    } catch {
      setError("網路錯誤，請稍後再試");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (!v) reset();
        onOpenChange(v);
      }}
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-foreground">
            新增病患
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            填寫基本資料。建立後可至個案頁面補充資訊與指派負責人。
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-foreground">
              病歷號 <span className="text-red-500">*</span>
            </span>
            <Input
              value={patientNo}
              onChange={(e) => setPatientNo(e.target.value)}
              placeholder="例如：P-00012"
              disabled={submitting}
              required
            />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-foreground">
              姓名 <span className="text-red-500">*</span>
            </span>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="例如：王小明"
              disabled={submitting}
              required
            />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-foreground">
              出生日期
            </span>
            <Input
              type="date"
              value={dob}
              onChange={(e) => setDob(e.target.value)}
              disabled={submitting}
            />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-foreground">
              身分證末 4 碼
            </span>
            <Input
              value={idLast4}
              onChange={(e) => setIdLast4(e.target.value)}
              maxLength={4}
              placeholder="1234"
              disabled={submitting}
            />
          </label>
          <label className="block sm:col-span-2">
            <span className="mb-1.5 block text-xs font-semibold text-foreground">
              聯絡電話
            </span>
            <Input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="09xx-xxx-xxx"
              disabled={submitting}
            />
          </label>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700"
          >
            {error}
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              reset();
              onOpenChange(false);
            }}
            disabled={submitting}
          >
            取消
          </Button>
          <Button type="submit" disabled={submitting}>
            <UserPlus className="h-4 w-4" />
            {submitting ? "建立中…" : "建立"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
