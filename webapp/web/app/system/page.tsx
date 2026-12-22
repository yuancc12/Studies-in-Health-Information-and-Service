import Link from "next/link";
import {
  Activity,
  CheckCircle2,
  Cpu,
  Database,
  Users,
  XCircle,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { getSession, getAuthToken, API_BASE_SERVER } from "@/lib/session";
import { AccessDenied } from "@/components/access-denied";
import {
  ActivityTimeline,
  RefreshButton,
  type ActivityRow,
} from "./system-client";

export const metadata = { title: "系統監控 · HealthAgent" };

/* ----------------------- types ----------------------- */

interface DbHealth {
  ok: boolean;
  detail: string;
}

interface ActivityResponse {
  items?: ActivityRow[];
  counts?: Record<string, number>;
  status_counts?: Record<string, number>;
  [key: string]: unknown;
}

type Role = "super_admin" | "admin" | "staff";

interface SysUser {
  user_id: number | string;
  username: string;
  display_name: string | null;
  role: Role;
  is_active: boolean;
  created_at: string | null;
  last_login_at: string | null;
}

interface UsersResponse {
  items?: SysUser[];
}

const ROLE_LABEL: Record<Role, string> = {
  super_admin: "超級管理員",
  admin: "管理員",
  staff: "值班人員",
};

const ROLE_BADGE: Record<Role, "gold" | "navy" | "secondary"> = {
  super_admin: "gold",
  admin: "navy",
  staff: "secondary",
};

/* ----------------------- helpers ----------------------- */

async function safeFetch<T>(url: string, token: string | null): Promise<T | null> {
  try {
    const res = await fetch(url, {
      headers: { Authorization: `Bearer ${token ?? ""}` },
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

import { formatDateTime } from "@/lib/format";
function formatAbsolute(value: string | null | undefined): string {
  return formatDateTime(value);
}

function pickStatusCounts(activity: ActivityResponse | null): Record<string, number> {
  if (!activity) return {};
  if (activity.status_counts && typeof activity.status_counts === "object") {
    return activity.status_counts;
  }
  if (activity.counts && typeof activity.counts === "object") {
    // legacy shape: { running, completed, failed, total }
    const out: Record<string, number> = {};
    for (const [k, v] of Object.entries(activity.counts)) {
      if (k === "total") continue;
      if (typeof v === "number") out[k] = v;
    }
    return out;
  }
  return {};
}

function pickTotalActions(activity: ActivityResponse | null): number {
  if (!activity) return 0;
  const total = activity.counts?.total;
  if (typeof total === "number") return total;
  return activity.items?.length ?? 0;
}

const STATUS_COLOR: Record<string, string> = {
  success: "text-emerald-600",
  completed: "text-emerald-600",
  done: "text-emerald-600",
  ok: "text-emerald-600",
  running: "text-navy-600",
  pending: "text-navy-600",
  error: "text-red-600",
  failed: "text-red-600",
  fail: "text-red-600",
};

/* ----------------------- page ----------------------- */

export default async function SystemPage() {
  const user = await getSession();
  if (!user || user.role !== "super_admin") {
    return <AccessDenied message="系統監控僅限超級管理員檢視。" />;
  }

  const token = await getAuthToken();
  const [health, activity, usersRes] = await Promise.all([
    safeFetch<DbHealth>(`${API_BASE_SERVER}/api/system/db-health`, token),
    safeFetch<ActivityResponse>(
      `${API_BASE_SERVER}/api/system/agent-activity?limit=100`,
      token,
    ),
    safeFetch<UsersResponse>(`${API_BASE_SERVER}/api/users`, token),
  ]);

  const activityItems: ActivityRow[] = activity?.items ?? [];
  const statusCounts = pickStatusCounts(activity);
  const totalActions = pickTotalActions(activity);

  const users = usersRes?.items ?? [];
  const activeUsers = users.filter((u) => u.is_active).length;
  const inactiveUsers = users.length - activeUsers;

  return (
    <div className="space-y-6">
      <header className="flex items-start justify-between gap-4">
        <div>
          <div className="mb-1 inline-flex items-center gap-2">
            <Activity className="h-5 w-5 text-navy-600" />
            <span className="font-display text-sm font-semibold uppercase tracking-wider text-navy-600">
              System Monitor
            </span>
          </div>
          <h1 className="font-display text-3xl font-bold text-foreground">
            系統監控
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            代理活動、資源用量、Webhook 事件日誌。
          </p>
        </div>
        <RefreshButton />
      </header>

      {/* -------- Top row: 3 stat cards -------- */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {/* DB health */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-600/10 text-navy-600">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <CardTitle className="text-base">DB 健康</CardTitle>
                <CardDescription>Database connectivity</CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {health === null ? (
              <div className="flex items-center gap-2 text-sm text-amber-600">
                <XCircle className="h-4 w-4" />
                無法連線至 API
              </div>
            ) : health.ok ? (
              <div className="space-y-1.5">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                  <span className="font-display text-xl font-bold text-emerald-600">
                    正常
                  </span>
                </div>
                <p className="line-clamp-2 text-xs text-muted-foreground">
                  {health.detail || "connection ok"}
                </p>
              </div>
            ) : (
              <div className="space-y-1.5">
                <div className="flex items-center gap-2">
                  <XCircle className="h-5 w-5 text-red-500" />
                  <span className="font-display text-xl font-bold text-red-600">
                    異常
                  </span>
                </div>
                <p className="line-clamp-3 text-xs text-red-500/90">
                  {health.detail || "connection failed"}
                </p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Users */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-600/10 text-navy-600">
                <Users className="h-5 w-5" />
              </div>
              <div>
                <CardTitle className="text-base">使用者數</CardTitle>
                <CardDescription>Active accounts</CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {usersRes === null ? (
              <div className="text-sm text-muted-foreground">
                資料暫時無法取得
              </div>
            ) : (
              <div className="space-y-2">
                <div className="font-display text-3xl font-bold text-foreground">
                  {users.length}
                </div>
                <div className="flex items-center gap-4 text-xs">
                  <span className="inline-flex items-center gap-1.5 text-emerald-600">
                    <span className="h-2 w-2 rounded-full bg-emerald-500" />
                    啟用 {activeUsers}
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                    <span className="h-2 w-2 rounded-full bg-slate-300" />
                    停用 {inactiveUsers}
                  </span>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Agent activity */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-600/10 text-navy-600">
                <Cpu className="h-5 w-5" />
              </div>
              <div>
                <CardTitle className="text-base">代理活動</CardTitle>
                <CardDescription>Agent action totals</CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {activity === null ? (
              <div className="text-sm text-muted-foreground">
                資料暫時無法取得
              </div>
            ) : (
              <div className="space-y-2">
                <div className="font-display text-3xl font-bold text-foreground">
                  {totalActions}
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                  {Object.entries(statusCounts).length === 0 ? (
                    <span className="text-muted-foreground">無狀態統計</span>
                  ) : (
                    Object.entries(statusCounts).map(([k, v]) => (
                      <span
                        key={k}
                        className={`inline-flex items-center gap-1.5 font-semibold ${
                          STATUS_COLOR[k.toLowerCase()] ?? "text-muted-foreground"
                        }`}
                      >
                        <span className="h-2 w-2 rounded-full bg-current" />
                        {k} {v}
                      </span>
                    ))
                  )}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* -------- Middle: agent activity timeline -------- */}
      <section className="space-y-3">
        <div className="flex items-end justify-between">
          <div>
            <h2 className="font-display text-xl font-bold text-foreground">
              代理活動時間軸
            </h2>
            <p className="text-sm text-muted-foreground">
              最近 {Math.min(activityItems.length, 50)} 筆代理行動（點擊展開 payload）。
            </p>
          </div>
          <Badge variant="navy">共 {activityItems.length} 筆</Badge>
        </div>
        <Separator />
        {activity === null ? (
          <div className="rounded-xl border border-dashed border-border bg-white px-6 py-10 text-center text-sm text-muted-foreground">
            資料暫時無法取得
          </div>
        ) : (
          <ActivityTimeline items={activityItems} maxRows={50} />
        )}
      </section>

      {/* -------- Bottom: users overview -------- */}
      <section className="space-y-3">
        <div className="flex items-end justify-between">
          <div>
            <h2 className="font-display text-xl font-bold text-foreground">
              使用者總覽
            </h2>
            <p className="text-sm text-muted-foreground">
              快速瀏覽所有帳號狀態，前往使用者管理進行編輯。
            </p>
          </div>
          <Link href="/users">
            <Button variant="outline" size="sm">
              管理使用者
            </Button>
          </Link>
        </div>
        <Separator />
        {usersRes === null ? (
          <div className="rounded-xl border border-dashed border-border bg-white px-6 py-10 text-center text-sm text-muted-foreground">
            資料暫時無法取得
          </div>
        ) : users.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border bg-white px-6 py-10 text-center text-sm text-muted-foreground">
            尚無使用者資料。
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>帳號</TableHead>
                <TableHead>顯示名稱</TableHead>
                <TableHead>角色</TableHead>
                <TableHead>狀態</TableHead>
                <TableHead>最後登入</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {users.map((u) => (
                <TableRow key={String(u.user_id)}>
                  <TableCell className="font-medium">{u.username}</TableCell>
                  <TableCell className="text-sm text-muted-foreground">
                    {u.display_name ?? "—"}
                  </TableCell>
                  <TableCell>
                    <Badge variant={ROLE_BADGE[u.role] ?? "outline"}>
                      {ROLE_LABEL[u.role] ?? u.role}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    {u.is_active ? (
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-600">
                        <span className="h-2 w-2 rounded-full bg-emerald-500" />
                        啟用中
                      </span>
                    ) : (
                      <Badge variant="outline">已停用</Badge>
                    )}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {formatAbsolute(u.last_login_at)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </section>
    </div>
  );
}
