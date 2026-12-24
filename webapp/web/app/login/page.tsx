import type { Metadata } from "next";
import { LoginForm } from "./login-form";

export const metadata: Metadata = {
  title: "登入 · 健康管理 AI 助手",
};

export default function LoginPage({
  searchParams,
}: {
  searchParams?: Promise<{ next?: string }>;
}) {
  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden px-4 py-10">
      {/* 青綠山水背景 */}
      <div className="absolute inset-0 bg-gradient-to-b from-[#e8f2ea] via-[#ddeadd] to-[#cfe0cf]" />

      {/* 遠山 — 最淡最高，水墨暈染感 */}
      <svg aria-hidden className="pointer-events-none absolute bottom-0 left-0 w-full animate-mtn-far"
        viewBox="0 0 1440 460" preserveAspectRatio="xMidYMax slice" xmlns="http://www.w3.org/2000/svg"
        style={{ filter: "blur(2.5px)", opacity: 0.28 }}>
        <path d="M0,460 C60,210 190,255 310,165 C440,70 545,215 650,152 C755,88 870,205 990,118 C1110,28 1215,162 1330,122 C1395,100 1430,142 1440,128 L1440,460 Z" fill="#8ab898"/>
      </svg>

      {/* 中山 */}
      <svg aria-hidden className="pointer-events-none absolute bottom-0 left-0 w-full animate-mtn-mid"
        viewBox="0 0 1440 460" preserveAspectRatio="xMidYMax slice" xmlns="http://www.w3.org/2000/svg"
        style={{ filter: "blur(1px)", opacity: 0.42 }}>
        <path d="M0,460 C80,275 205,318 345,238 C490,155 590,292 730,252 C870,212 965,302 1100,242 C1220,188 1340,262 1440,232 L1440,460 Z" fill="#5a9068"/>
      </svg>

      {/* 近山 — 最深最清晰 */}
      <svg aria-hidden className="pointer-events-none absolute bottom-0 left-0 w-full animate-mtn-near"
        viewBox="0 0 1440 460" preserveAspectRatio="xMidYMax slice" xmlns="http://www.w3.org/2000/svg"
        style={{ opacity: 0.62 }}>
        <path d="M0,460 C125,348 268,378 408,330 C548,282 648,342 790,315 C932,288 1052,342 1188,316 C1308,294 1395,328 1440,316 L1440,460 Z" fill="#2e5c3a"/>
      </svg>

      {/* 山腳雲霧帶 */}
      <div className="absolute inset-x-0 bottom-0 h-32 bg-gradient-to-t from-[#ddeadd]/80 to-transparent pointer-events-none" />

      <div className="relative z-10 w-full max-w-md">
        <div className="mb-6 text-center">
          <h1 className="font-display text-3xl font-bold tracking-tight text-[#2a2420]">
            健康管理 AI 助手
          </h1>
          <p className="mt-2 text-sm text-[#5a5248]">
            HealthAgent · Clinical Research Platform
          </p>
        </div>

        <div className="rounded-3xl border border-white/10 bg-white p-8 shadow-xl">
          <LoginFormSearchParamsBoundary searchParams={searchParams} />
        </div>

        <p className="mt-6 text-center text-xs text-[#6a6258]">
          ⚠️ 僅限授權人員使用 · Authorized personnel only
        </p>
      </div>
    </div>
  );
}

// Thin boundary so the server component can pass resolved `next` to the client form.
async function LoginFormSearchParamsBoundary({
  searchParams,
}: {
  searchParams?: Promise<{ next?: string }>;
}) {
  const sp = (await searchParams) ?? {};
  return <LoginForm nextPath={sp.next ?? "/"} />;
}
