import { Lock } from "lucide-react";
import { cn } from "@/lib/utils";

export interface LiveFrame {
  dataUrl: string | null;
  url: string;
  title: string;
  shotNum: number;
}

export function LiveBrowser({
  frame,
  done,
  model,
  tick,
  nSteps,
  duration,
}: {
  frame: LiveFrame;
  done: boolean;
  model?: string;
  tick: number;
  nSteps: number;
  duration: number;
}) {
  const urlText =
    frame.url ||
    (done
      ? `healthagent://report?steps=${nSteps}&duration=${duration.toFixed(1)}s`
      : "初始化無頭瀏覽器…");

  return (
    <div className="overflow-hidden rounded-2xl border bg-white shadow-premium">
      {/* chrome bar */}
      <div className="flex items-center gap-3 border-b bg-gradient-to-b from-slate-100 to-slate-200 px-3 py-2.5">
        <div className="flex gap-1.5">
          <span className="h-3 w-3 rounded-full bg-red-400" />
          <span className="h-3 w-3 rounded-full bg-amber-400" />
          <span className="h-3 w-3 rounded-full bg-emerald-400" />
        </div>
        <div className="flex min-w-0 flex-1 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs text-muted-foreground">
          <Lock className="h-3 w-3 text-emerald-500" />
          <span className="truncate">{urlText}</span>
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold tracking-wider text-white",
            done ? "bg-emerald-500" : "bg-red-500"
          )}
        >
          <span
            className={cn(
              "h-1.5 w-1.5 rounded-full bg-white",
              !done && "animate-pulse-dot"
            )}
          />
          {done ? "COMPLETED" : "LIVE"}
        </span>
      </div>

      {/* viewport */}
      <div className="relative flex min-h-[340px] items-center justify-center bg-gradient-to-b from-slate-50 to-slate-100">
        {frame.dataUrl ? (
          <img
            src={frame.dataUrl}
            alt="live browser"
            className="block h-auto w-full"
          />
        ) : (
          <div className="relative z-10 flex max-w-md flex-col items-center text-center">
            <div
              className={cn(
                "mb-5 flex h-20 w-20 items-center justify-center rounded-3xl text-3xl text-white shadow-premium",
                done
                  ? "bg-gradient-to-br from-gold-600 to-gold-400"
                  : "animate-shimmer bg-gradient-to-br from-navy-600 via-navy-500 to-gold-400"
              )}
            >
              {done ? "✅" : "🌐"}
            </div>
            <div className="font-display text-xl font-bold text-navy-700">
              {done ? "研究完成" : "AI 瀏覽器運行中"}
            </div>
            <div className="mt-1 text-sm text-muted-foreground">
              {done
                ? "三位 AI 代理已協同完成本次任務"
                : "正在搜尋權威醫療資源，請稍候…"}
            </div>
          </div>
        )}
      </div>

      {/* footer */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t bg-slate-50 px-4 py-2 text-xs text-muted-foreground">
        {done ? (
          <>
            <Stat label="耗時" value={`${duration.toFixed(1)}s`} />
            <Stat label="步數" value={String(nSteps)} />
            <Stat label="幀數" value={`#${frame.shotNum}`} />
          </>
        ) : (
          <>
            <Stat label="節拍" value={`#${tick}`} />
            <Stat label="即時幀" value={`#${frame.shotNum}`} />
            <Stat label="模型" value={model ?? "—"} />
          </>
        )}
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      {label}
      <span className="font-display font-bold text-navy-600">{value}</span>
    </span>
  );
}
