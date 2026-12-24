"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { Activity, BarChart3, Bot, LogOut, Users, UserCog } from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { logout } from "@/lib/api";
import type { Role, User } from "@/lib/session";

type NavItem = {
  href: string;
  label: string;
  sub: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: Role[];
};

const ALL_ITEMS: NavItem[] = [
  { href: "/", label: "AI 助手", sub: "Research · Staff", icon: Bot, roles: ["super_admin", "admin", "staff"] },
  { href: "/patients", label: "病患中心", sub: "Patient Hub", icon: Users, roles: ["super_admin", "admin", "staff"] },
  { href: "/risk", label: "住院風險評估", sub: "Risk Assessment", icon: BarChart3, roles: ["super_admin", "admin", "staff"] },
  { href: "/system", label: "系統監控", sub: "System Monitor", icon: Activity, roles: ["super_admin", "admin"] },
  { href: "/users", label: "使用者管理", sub: "User Management", icon: UserCog, roles: ["super_admin"] },
];

const ROLE_LABEL: Record<Role, string> = {
  super_admin: "超級管理員",
  admin: "管理員",
  staff: "值班人員",
};

const ROLE_VARIANT: Record<Role, "gold" | "navy" | "secondary"> = {
  super_admin: "gold",
  admin: "navy",
  staff: "secondary",
};

export function Sidebar({ user }: { user: User }) {
  const pathname = usePathname();
  const router = useRouter();
  const [loggingOut, setLoggingOut] = useState(false);

  const items = ALL_ITEMS.filter((it) => it.roles.includes(user.role));

  async function onLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } finally {
      router.replace("/login");
      router.refresh();
    }
  }

  return (
    <aside className="sidebar-gradient sticky top-0 hidden h-screen w-64 shrink-0 flex-col px-5 py-7 text-slate-100 lg:flex">
      <div className="flex items-center gap-3 px-2">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/15 text-lg">
          🩺
        </div>
        <div>
          <div className="font-display text-base font-bold leading-tight text-white">
            HealthAgent
          </div>
          <div className="text-xs text-slate-400">健康管理 AI 平台</div>
        </div>
      </div>

      <nav className="mt-8 flex flex-1 flex-col gap-1">
        {items.map(({ href, label, sub, icon: Icon }) => {
          const active =
            href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                "group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-all",
                active
                  ? "bg-white/10 text-white shadow-inner ring-1 ring-white/10"
                  : "text-slate-300 hover:bg-white/5 hover:text-white"
              )}
            >
              <span
                className={cn(
                  "flex h-9 w-9 items-center justify-center rounded-lg transition-colors",
                  active
                    ? "bg-white/20 text-white"
                    : "bg-white/5 text-slate-300 group-hover:bg-white/10"
                )}
              >
                <Icon className="h-4 w-4" />
              </span>
              <span className="flex flex-col leading-tight">
                <span className="font-display font-semibold">{label}</span>
                <span className="text-[10px] uppercase tracking-wider text-slate-400">
                  {sub}
                </span>
              </span>
            </Link>
          );
        })}
      </nav>

      <div className="mt-6 space-y-3 rounded-xl border border-white/10 bg-white/5 p-4">
        <div className="flex items-center gap-3">
          <Avatar className="h-10 w-10 shrink-0 ring-2 ring-white/20">
            <AvatarFallback className="bg-white/20 text-white text-sm font-bold">
              {user.display_name.charAt(0).toUpperCase()}
            </AvatarFallback>
          </Avatar>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-semibold text-white">
              {user.display_name}
            </div>
            <div className="mt-1 flex items-center gap-2">
              <Badge variant={ROLE_VARIANT[user.role]} className="text-[10px]">
                {ROLE_LABEL[user.role]}
              </Badge>
              <span className="truncate text-[10px] text-slate-400">
                @{user.username}
              </span>
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={onLogout}
          disabled={loggingOut}
          className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-semibold text-slate-200 transition-colors hover:bg-white/15 disabled:opacity-50"
        >
          <LogOut className="h-3.5 w-3.5" />
          {loggingOut ? "登出中…" : "登出"}
        </button>
      </div>
    </aside>
  );
}
