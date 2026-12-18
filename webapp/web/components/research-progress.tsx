import { cn } from "@/lib/utils";
import type { AgentKey, AgentStatus } from "@/lib/types";

export type ResearchPhase = "idle" | "planning" | "searching" | "summarizing" | "done";

export function phaseFromStatuses(
  statuses: Partial<Record<AgentKey, AgentStatus>>,
  done: boolean
): ResearchPhase {
  if (done) return "done";
  if (statuses.analyst === "active") return "summarizing";
  if (statuses.browser === "active") return "searching";
  if (statuses.planner === "active") return "planning";
  // If anything is already marked done but nothing active yet, keep flowing forward.
  if (statuses.browser === "done" || statuses.analyst === "done") return "summarizing";
  if (statuses.planner === "done") return "searching";
  return "idle";
}

const PERCENT: Record<ResearchPhase, number> = {
  idle: 0,
  planning: 33,
  searching: 66,
  summarizing: 90,
  done: 100,
};

const LABEL: Record<ResearchPhase, string> = {
  idle: "待命",
  planning: "規劃中",
  searching: "搜尋中",
  summarizing: "彙整中",
  done: "完成",
};

export function ResearchProgress({ phase }: { phase: ResearchPhase }) {
  const pct = PERCENT[phase];
  const steps: { key: ResearchPhase; label: string }[] = [
    { key: "planning", label: "規劃" },
    { key: "searching", label: "搜尋" },
    { key: "summarizing", label: "彙整" },
    { key: "done", label: "完成" },
  ];
  const order: ResearchPhase[] = ["idle", "planning", "searching", "summarizing", "done"];
  const currentIdx = order.indexOf(phase);

  return (
    <div className="rounded-2xl border bg-white p-4 shadow-soft">
      <div className="mb-2 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span
            className={cn(
              "inline-flex h-2 w-2 rounded-full",
              phase === "done" ? "bg-emerald-500" : "animate-pulse-dot bg-navy-500"
            )}
          />
          <span className="font-display text-sm font-semibold text-foreground">
            研究進度 · {LABEL[phase]}
          </span>
        </div>
        <span className="text-xs font-semibold text-muted-foreground">{pct}%</span>
      </div>

      <div className="relative h-2 w-full overflow-hidden rounded-full bg-muted">
        <div
          className={cn(
            "h-full rounded-full bg-gradient-to-r from-navy-600 via-navy-500 to-gold-400 transition-all duration-500 ease-out",
            phase !== "done" && "animate-shimmer"
          )}
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="mt-3 grid grid-cols-4 gap-2 text-center text-[10px] font-semibold uppercase tracking-wider">
        {steps.map((s, i) => {
          const reached = currentIdx >= order.indexOf(s.key);
          return (
            <div
              key={s.key}
              className={cn(
                "transition-colors",
                reached ? "text-navy-600" : "text-muted-foreground/50"
              )}
            >
              {s.label}
            </div>
          );
        })}
      </div>
    </div>
  );
}
