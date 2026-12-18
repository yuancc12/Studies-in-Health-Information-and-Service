import { Target, Globe, ClipboardList } from "lucide-react";
import { cn } from "@/lib/utils";
import type { AgentKey, AgentStatus } from "@/lib/types";

interface AgentDef {
  key: AgentKey;
  icon: React.ComponentType<{ className?: string }>;
  name: string;
  desc: string;
  accent: string;
  iconBg: string;
}

const AGENTS: AgentDef[] = [
  {
    key: "planner",
    icon: Target,
    name: "健康策略規劃師",
    desc: "解析需求 · 擬定查詢方向",
    accent: "from-navy-700 to-navy-500",
    iconBg: "bg-blue-100 text-navy-600",
  },
  {
    key: "browser",
    icon: Globe,
    name: "醫療資源探勘員",
    desc: "操控瀏覽器 · 搜尋權威資料",
    accent: "from-navy-500 to-sky-400",
    iconBg: "bg-sky-100 text-sky-600",
  },
  {
    key: "analyst",
    icon: ClipboardList,
    name: "健康資訊分析師",
    desc: "彙整證據 · 產出專業報告",
    accent: "from-gold-600 to-gold-400",
    iconBg: "bg-gold-100 text-gold-600",
  },
];

const LABEL: Record<AgentStatus, string> = {
  waiting: "待命",
  active: "執行中",
  done: "已完成",
};

export function AgentCards({
  statuses,
}: {
  statuses: Partial<Record<AgentKey, AgentStatus>>;
}) {
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
      {AGENTS.map((a) => {
        const s: AgentStatus = statuses[a.key] ?? "waiting";
        const Icon = a.icon;
        return (
          <div
            key={a.key}
            className={cn(
              "relative overflow-hidden rounded-2xl border bg-white p-5 transition-all",
              s === "active" && "-translate-y-0.5 shadow-premium",
              s === "done" && "border-gold-300 bg-gold-50",
              s === "waiting" && "opacity-70"
            )}
          >
            <div
              className={cn(
                "absolute inset-x-0 top-0 h-1 bg-gradient-to-r",
                a.accent,
                s === "active" && "h-1.5"
              )}
            />
            <div
              className={cn(
                "mb-3 flex h-12 w-12 items-center justify-center rounded-xl",
                a.iconBg,
                s === "active" && "animate-shimmer"
              )}
            >
              <Icon className="h-5 w-5" />
            </div>
            <div className="font-display text-sm font-bold text-foreground">
              {a.name}
            </div>
            <div className="mt-0.5 text-xs text-muted-foreground">
              {a.desc}
            </div>
            <div className="mt-3">
              <span
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                  s === "waiting" && "bg-muted text-muted-foreground",
                  s === "active" && "bg-blue-100 text-navy-600",
                  s === "done" && "bg-gold-100 text-gold-600"
                )}
              >
                <span
                  className={cn(
                    "h-1.5 w-1.5 rounded-full bg-current",
                    s === "active" && "animate-pulse-dot"
                  )}
                />
                {LABEL[s]}
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
}
