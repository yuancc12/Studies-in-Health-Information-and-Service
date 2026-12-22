"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { KeyRound, Pencil, Shield, ShieldOff, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Dialog } from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export type Role = "super_admin" | "admin" | "staff";

export interface User {
  user_id: number;
  username: string;
  display_name: string | null;
  role: Role;
  is_active: boolean;
  created_at: string | null;
  last_login_at: string | null;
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

import { formatDateTime as formatDate } from "@/lib/format";

async function readError(res: Response): Promise<string> {
  try {
    const text = await res.text();
    if (!text) return `HTTP ${res.status}`;
    try {
      const data = JSON.parse(text);
      if (typeof data?.detail === "string") return data.detail;
      if (Array.isArray(data?.detail)) {
        return data.detail
          .map((d: { msg?: string }) => d?.msg ?? JSON.stringify(d))
          .join("; ");
      }
      return text;
    } catch {
      return text;
    }
  } catch {
    return `HTTP ${res.status}`;
  }
}

export function UsersClient({
  initialUsers,
  initialError,
}: {
  initialUsers: User[];
  initialError: string | null;
}) {
  const router = useRouter();
  const [error, setError] = React.useState<string | null>(initialError);
  const [rowBusyId, setRowBusyId] = React.useState<number | null>(null);
  const [createOpen, setCreateOpen] = React.useState(false);
  const [resetTarget, setResetTarget] = React.useState<User | null>(null);
  const [editTarget, setEditTarget] = React.useState<User | null>(null);

  const users = initialUsers;

  async function patchUser(id: number, body: Record<string, unknown>) {
    setError(null);
    setRowBusyId(id);
    try {
      const res = await fetch(`/api/proxy/users/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        setError(await readError(res));
        return;
      }
      router.refresh();
    } catch {
      setError("網路錯誤，請稍後再試。");
    } finally {
      setRowBusyId(null);
    }
  }

  return (
    <div className="space-y-4">
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          共 {users.length} 位使用者
        </p>
        <Button onClick={() => setCreateOpen(true)}>
          <UserPlus className="h-4 w-4" />
          建立使用者
        </Button>
      </div>

      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>帳號</TableHead>
            <TableHead>顯示名稱</TableHead>
            <TableHead>角色</TableHead>
            <TableHead>狀態</TableHead>
            <TableHead>建立時間</TableHead>
            <TableHead>最後登入</TableHead>
            <TableHead className="text-right">操作</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {users.length === 0 && (
            <TableRow>
              <TableCell colSpan={7} className="py-10 text-center text-sm text-muted-foreground">
                尚無使用者資料。
              </TableCell>
            </TableRow>
          )}
          {users.map((u) => {
            const busy = rowBusyId === u.user_id;
            return (
              <TableRow key={u.user_id}>
                <TableCell className="font-medium">{u.username}</TableCell>
                <TableCell>{u.display_name ?? "—"}</TableCell>
                <TableCell>
                  <div className="flex items-center gap-2">
                    <Badge variant={ROLE_BADGE[u.role]}>{ROLE_LABEL[u.role]}</Badge>
                    <select
                      disabled={busy}
                      value={u.role}
                      onChange={(e) =>
                        patchUser(u.user_id, { role: e.target.value as Role })
                      }
                      className="h-8 rounded-lg border border-border bg-white px-2 text-xs shadow-sm outline-none transition-all focus:border-primary focus:ring-2 focus:ring-primary/10 disabled:opacity-50"
                    >
                      <option value="super_admin">超級管理員</option>
                      <option value="admin">管理員</option>
                      <option value="staff">值班人員</option>
                    </select>
                  </div>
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
                  {formatDate(u.created_at)}
                </TableCell>
                <TableCell className="text-xs text-muted-foreground">
                  {formatDate(u.last_login_at)}
                </TableCell>
                <TableCell>
                  <div className="flex items-center justify-end gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busy}
                      onClick={() => setResetTarget(u)}
                    >
                      <KeyRound className="h-3.5 w-3.5" />
                      重設密碼
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busy}
                      onClick={() => setEditTarget(u)}
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      編輯
                    </Button>
                    <Button
                      size="sm"
                      variant={u.is_active ? "outline" : "default"}
                      disabled={busy}
                      onClick={() =>
                        patchUser(u.user_id, { is_active: !u.is_active })
                      }
                    >
                      {u.is_active ? (
                        <>
                          <ShieldOff className="h-3.5 w-3.5" />
                          停用
                        </>
                      ) : (
                        <>
                          <Shield className="h-3.5 w-3.5" />
                          復用
                        </>
                      )}
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>

      <CreateUserDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onError={setError}
        onSuccess={() => {
          setCreateOpen(false);
          router.refresh();
        }}
      />

      <ResetPasswordDialog
        user={resetTarget}
        onClose={() => setResetTarget(null)}
        onError={setError}
        onSuccess={() => {
          setResetTarget(null);
          router.refresh();
        }}
      />

      <EditUserDialog
        user={editTarget}
        onClose={() => setEditTarget(null)}
        onError={setError}
        onSuccess={() => {
          setEditTarget(null);
          router.refresh();
        }}
      />
    </div>
  );
}

function CreateUserDialog({
  open,
  onOpenChange,
  onSuccess,
  onError,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSuccess: () => void;
  onError: (msg: string | null) => void;
}) {
  const [username, setUsername] = React.useState("");
  const [displayName, setDisplayName] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [role, setRole] = React.useState<Role>("staff");
  const [isActive, setIsActive] = React.useState(true);
  const [submitting, setSubmitting] = React.useState(false);
  const [localError, setLocalError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (open) {
      setUsername("");
      setDisplayName("");
      setPassword("");
      setRole("staff");
      setIsActive(true);
      setLocalError(null);
    }
  }, [open]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLocalError(null);
    if (!username.trim()) {
      setLocalError("請輸入帳號。");
      return;
    }
    if (password.length < 6) {
      setLocalError("密碼至少 6 個字元。");
      return;
    }
    setSubmitting(true);
    try {
      const res = await fetch("/api/proxy/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: username.trim(),
          password,
          display_name: displayName.trim() || null,
          role,
          is_active: isActive,
        }),
      });
      if (!res.ok) {
        const msg = await readError(res);
        setLocalError(msg);
        onError(msg);
        return;
      }
      onError(null);
      onSuccess();
    } catch {
      const msg = "網路錯誤，請稍後再試。";
      setLocalError(msg);
      onError(msg);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-foreground">
            建立使用者
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            新帳號建立後即可登入系統。
          </p>
        </div>

        {localError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {localError}
          </div>
        )}

        <div className="space-y-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted-foreground">
              帳號 *
            </label>
            <Input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="例：nurse01"
              autoFocus
              required
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted-foreground">
              顯示名稱
            </label>
            <Input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="例：王小美"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted-foreground">
              密碼 * (至少 6 字元)
            </label>
            <Input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={6}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted-foreground">
              角色
            </label>
            <div className="flex gap-2">
              {(["super_admin", "admin", "staff"] as Role[]).map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => setRole(r)}
                  className={
                    role === r
                      ? "rounded-full border border-navy-600 bg-navy-600 px-3 py-1 text-xs font-semibold text-white"
                      : "rounded-full border border-border bg-white px-3 py-1 text-xs font-semibold text-muted-foreground hover:bg-muted"
                  }
                >
                  {ROLE_LABEL[r]}
                </button>
              ))}
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
              className="h-4 w-4 rounded border-border"
            />
            建立後立即啟用
          </label>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={submitting}
          >
            取消
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting ? "建立中…" : "建立"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function EditUserDialog({
  user,
  onClose,
  onSuccess,
  onError,
}: {
  user: User | null;
  onClose: () => void;
  onSuccess: () => void;
  onError: (msg: string | null) => void;
}) {
  const [displayName, setDisplayName] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [localError, setLocalError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (user) {
      setDisplayName(user.display_name ?? "");
      setLocalError(null);
    }
  }, [user]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!user) return;
    setLocalError(null);
    if (!displayName.trim()) {
      setLocalError("顯示名稱不可為空。");
      return;
    }
    setSubmitting(true);
    try {
      const res = await fetch(`/api/proxy/users/${user.user_id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ display_name: displayName.trim() }),
      });
      if (!res.ok) {
        const msg = await readError(res);
        setLocalError(msg);
        onError(msg);
        return;
      }
      onError(null);
      onSuccess();
    } catch {
      const msg = "網路錯誤，請稍後再試。";
      setLocalError(msg);
      onError(msg);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={!!user} onOpenChange={(o) => !o && onClose()}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-foreground">
            編輯使用者
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            帳號：<span className="font-semibold text-foreground">{user?.username}</span>
          </p>
        </div>

        {localError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {localError}
          </div>
        )}

        <div>
          <label className="mb-1 block text-xs font-semibold text-muted-foreground">
            顯示名稱
          </label>
          <Input
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            placeholder="例：王小美"
            autoFocus
            required
          />
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
            取消
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting ? "儲存中…" : "儲存"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function ResetPasswordDialog({
  user,
  onClose,
  onSuccess,
  onError,
}: {
  user: User | null;
  onClose: () => void;
  onSuccess: () => void;
  onError: (msg: string | null) => void;
}) {
  const [newPassword, setNewPassword] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [localError, setLocalError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (user) {
      setNewPassword("");
      setLocalError(null);
    }
  }, [user]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!user) return;
    setLocalError(null);
    if (newPassword.length < 6) {
      setLocalError("密碼至少 6 個字元。");
      return;
    }
    setSubmitting(true);
    try {
      const res = await fetch(`/api/proxy/users/${user.user_id}/reset-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ new_password: newPassword }),
      });
      if (!res.ok) {
        const msg = await readError(res);
        setLocalError(msg);
        onError(msg);
        return;
      }
      onError(null);
      onSuccess();
    } catch {
      const msg = "網路錯誤，請稍後再試。";
      setLocalError(msg);
      onError(msg);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={!!user} onOpenChange={(o) => !o && onClose()}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-foreground">
            重設密碼
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            將為 <span className="font-semibold text-foreground">{user?.username}</span> 設定新密碼。
          </p>
        </div>

        {localError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {localError}
          </div>
        )}

        <div>
          <label className="mb-1 block text-xs font-semibold text-muted-foreground">
            新密碼 (至少 6 字元)
          </label>
          <Input
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            autoFocus
            required
            minLength={6}
          />
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
            取消
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting ? "送出中…" : "確認重設"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
