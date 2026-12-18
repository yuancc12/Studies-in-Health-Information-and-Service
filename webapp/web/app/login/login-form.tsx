"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Lock, LogIn, User as UserIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function LoginForm({ nextPath }: { nextPath: string }) {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const u = username.trim();
    const p = password;
    if (!u || !p) {
      setError("請輸入帳號與密碼");
      return;
    }
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: u, password: p }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({ error: "登入失敗" }));
        setError(data?.error ?? "登入失敗，請稍後再試");
        return;
      }
      // Navigate to intended destination
      startTransition(() => {
        router.replace(nextPath || "/");
        router.refresh();
      });
    } catch {
      setError("網路錯誤，請確認後端是否運行");
    }
  }

  const busy = pending;

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <div>
        <h2 className="font-display text-xl font-bold text-foreground">
          歡迎回來
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">
          請使用您的工作帳號登入以開始使用。
        </p>
      </div>

      <div className="space-y-4">
        <label className="block">
          <span className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-foreground">
            <UserIcon className="h-3.5 w-3.5" />
            帳號
          </span>
          <Input
            type="text"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="例如：nurse.wang"
            disabled={busy}
            autoFocus
          />
        </label>

        <label className="block">
          <span className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-foreground">
            <Lock className="h-3.5 w-3.5" />
            密碼
          </span>
          <Input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="請輸入密碼"
            disabled={busy}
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

      <Button
        type="submit"
        size="lg"
        disabled={busy}
        className="w-full"
      >
        <LogIn className="h-4 w-4" />
        {busy ? "登入中…" : "登入"}
      </Button>

      <p className="text-center text-[11px] text-muted-foreground">
        遇到問題請聯繫系統管理員
      </p>
    </form>
  );
}
