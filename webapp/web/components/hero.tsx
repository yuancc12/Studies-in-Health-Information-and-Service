"use client";

import { useEffect, useState } from "react";

const WEEKDAY = ["週日", "週一", "週二", "週三", "週四", "週五", "週六"];

function greetingFor(hour: number): { hi: string; sub: string } {
  if (hour >= 5 && hour < 11) return { hi: "早安", sub: "祝您今天擁有好心情" };
  if (hour >= 11 && hour < 13) return { hi: "午安", sub: "記得補充水分、稍作休息" };
  if (hour >= 13 && hour < 18) return { hi: "下午好", sub: "工作辛苦，別忘了伸展一下" };
  if (hour >= 18 && hour < 22) return { hi: "晚安", sub: "辛苦了，今天也謝謝您的照護" };
  return { hi: "深夜辛苦了", sub: "值班途中請注意自身狀態與休息" };
}

function pad(n: number) {
  return String(n).padStart(2, "0");
}

// Stagger helper: delay + backwards fill-mode so the element stays invisible
// until its delay fires (otherwise it flashes at final position for a frame).
function enterStyle(delayMs: number): React.CSSProperties {
  return { animationDelay: `${delayMs}ms`, animationFillMode: "backwards" };
}

export function Hero() {
  // `ready` flips exactly once — AFTER both the user name has resolved
  // (or failed) and the first clock tick has fired. Only then do we mount
  // the greeting / clock nodes, so their slide-in animation plays once
  // with the correct, final content (no "早安 → 下午好" text swap).
  const [ready, setReady] = useState(false);
  const [now, setNow] = useState<Date | null>(null);
  const [name, setName] = useState<string>("");

  useEffect(() => {
    let aborted = false;
    let intervalId: ReturnType<typeof setInterval> | null = null;

    const reveal = () => {
      if (aborted) return;
      setNow(new Date());
      setReady(true);
      intervalId = setInterval(() => {
        if (!aborted) setNow(new Date());
      }, 1000);
    };

    fetch("/api/auth/me")
      .then((r) => (r.ok ? r.json() : null))
      .then((u) => {
        if (aborted) return;
        if (u) setName(u.display_name || u.username || "");
        reveal();
      })
      .catch(() => reveal());

    return () => {
      aborted = true;
      if (intervalId !== null) clearInterval(intervalId);
    };
  }, []);

  const hour = now?.getHours() ?? 0;
  const { hi, sub } = greetingFor(hour);
  const dateText = now
    ? `${now.getFullYear()}年${now.getMonth() + 1}月${now.getDate()}日 ${WEEKDAY[now.getDay()]}`
    : "";
  const timeHHMM = now ? `${pad(hour)}:${pad(now.getMinutes())}` : "";
  const timeSec = now ? pad(now.getSeconds()) : "";

  return (
    <section className="relative overflow-hidden rounded-3xl hero-gradient p-10 shadow-premium md:p-12">
      <div className="pointer-events-none absolute -right-20 -top-32 h-[500px] w-[500px] rounded-full bg-white/20 blur-3xl animate-float" />
      <div className="pointer-events-none absolute -bottom-32 -left-16 h-[400px] w-[400px] rounded-full bg-white/10 blur-3xl animate-float" />

      <div className="relative z-10 grid gap-8 md:grid-cols-[1fr_auto] md:items-center">
        <div className="min-h-[9rem] max-w-3xl">
          <div
            className="inline-flex animate-slide-in items-center gap-2 rounded-full border border-white/25 bg-white/15 px-4 py-1 text-xs font-medium text-white backdrop-blur"
            style={enterStyle(0)}
          >
            <span className="relative inline-flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-300 opacity-75" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
            </span>
            HEALTH MANAGEMENT · CLINICAL RESEARCH · AI MULTI-AGENT
          </div>

          {ready && (
            <>
              <h1
                className="mt-5 animate-slide-in font-display text-4xl font-bold tracking-tight text-white md:text-5xl"
                style={enterStyle(120)}
              >
                {hi}
                {name ? `，${name}` : ""}
              </h1>
              <p
                className="mt-2 animate-slide-in text-sm leading-relaxed text-white/90 md:text-base"
                style={enterStyle(220)}
              >
                {sub}。健康管理 AI 助手隨時待命，為您擬定查詢策略、彙整專業健康報告。
              </p>
            </>
          )}
        </div>

        {/* Reserve the clock column space pre-reveal so the layout doesn't jump. */}
        <div className="min-h-[120px] md:min-w-[220px]">
          {ready && (
            <div
              className="relative animate-slide-in rounded-2xl border border-white/20 bg-white/10 p-5 text-right backdrop-blur-sm"
              style={enterStyle(320)}
            >
              <div className="text-[10px] font-semibold uppercase tracking-[0.2em] text-white/70">
                Taipei · 現在
              </div>
              <div className="mt-1 flex items-baseline justify-end gap-1 font-display font-bold tabular-nums text-white">
                <span className="text-5xl md:text-6xl">{timeHHMM}</span>
                <span className="text-xl text-white/70 md:text-2xl">:{timeSec}</span>
              </div>
              <div className="mt-2 text-xs text-white/80">{dateText}</div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
