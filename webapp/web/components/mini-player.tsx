"use client";

import { useState } from "react";
import { Maximize2, Minimize2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { LiveFrame } from "./live-browser";

export function MiniPlayer({
  frame,
  done,
  model,
}: {
  frame: LiveFrame;
  done: boolean;
  model?: string;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div
      onClick={() => setExpanded((e) => !e)}
      className={cn(
        "fixed bottom-6 right-6 z-50 cursor-zoom-in overflow-hidden rounded-2xl bg-slate-900 shadow-2xl ring-1 ring-white/10 transition-all duration-300 animate-slide-in",
        expanded ? "w-[min(760px,70vw)] cursor-zoom-out" : "w-[380px]"
      )}
    >
      <div className="flex items-center gap-2 border-b border-white/5 bg-gradient-to-r from-slate-800 to-slate-900 px-3 py-2">
        <span
          className={cn(
            "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-extrabold tracking-wider text-white",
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
        <span className="flex-1 truncate text-[11px] text-slate-300">
          {frame.title || frame.url || "AI 瀏覽器 · 背景執行"}
        </span>
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setExpanded((v) => !v);
          }}
          className="inline-flex items-center gap-1 rounded-md border border-white/15 bg-white/5 px-2 py-0.5 text-[10px] font-semibold text-slate-200 hover:bg-white/15"
        >
          {expanded ? (
            <Minimize2 className="h-3 w-3" />
          ) : (
            <Maximize2 className="h-3 w-3" />
          )}
          {expanded ? "縮小" : "放大"}
        </button>
      </div>

      <div className="relative flex min-h-[220px] items-center justify-center bg-black">
        {frame.dataUrl ? (
          <img
            src={frame.dataUrl}
            alt="live stream"
            className="block h-auto w-full"
          />
        ) : (
          <div className="px-6 py-10 text-center text-xs text-slate-400">
            <div className="mb-1 text-sm text-slate-300">等待瀏覽器啟動…</div>
            <div className="text-[10px] text-slate-500">
              正在初始化 Chromium
            </div>
          </div>
        )}
      </div>

      <div className="flex justify-between border-t border-white/5 bg-slate-900 px-3 py-1.5 text-[10px] text-slate-400">
        <span>
          幀{" "}
          <span className="font-bold text-gold-300">#{frame.shotNum}</span>
        </span>
        <span>
          模型 <span className="font-bold text-gold-300">{model ?? "—"}</span>
        </span>
      </div>
    </div>
  );
}
