export function Hero() {
  return (
    <section className="relative overflow-hidden rounded-3xl hero-gradient p-10 shadow-premium md:p-12">
      <div className="pointer-events-none absolute -right-20 -top-32 h-[500px] w-[500px] rounded-full bg-white/20 blur-3xl animate-float" />
      <div className="pointer-events-none absolute -bottom-32 -left-16 h-[400px] w-[400px] rounded-full bg-white/10 blur-3xl animate-float" />

      <div className="relative z-10 max-w-3xl">
        <div className="inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/15 px-4 py-1 text-xs font-medium text-white backdrop-blur">
          <span className="relative inline-flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-300 opacity-75" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
          </span>
          HEALTH MANAGEMENT · CLINICAL RESEARCH · AI MULTI-AGENT
        </div>

        <h1 className="mt-5 font-display text-4xl font-bold tracking-tight text-white md:text-5xl">
          健康管理 AI 助手
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-white/85 md:text-base">
          為健康管理師、照護人員設計的智慧研究工具。三位 AI 代理協同運作：
          擬定查詢策略、搜尋權威醫療資源、彙整專業健康報告，全程背景執行不干擾您的工作。
        </p>
      </div>
    </section>
  );
}
