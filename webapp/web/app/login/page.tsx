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
      {/* backdrop */}
      <div className="absolute inset-0 -z-10 bg-gradient-to-br from-navy-700 via-navy-600 to-navy-500" />
      <div className="pointer-events-none absolute -right-32 -top-40 -z-10 h-[520px] w-[520px] rounded-full bg-gold-400/25 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-40 -left-24 -z-10 h-[440px] w-[440px] rounded-full bg-sky-400/15 blur-3xl" />

      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-navy-500 to-gold-400 text-2xl shadow-premium">
            🩺
          </div>
          <h1 className="font-display text-3xl font-bold tracking-tight text-white">
            健康管理 AI 助手
          </h1>
          <p className="mt-2 text-sm text-white/75">
            HealthAgent · Clinical Research Platform
          </p>
        </div>

        <div className="rounded-3xl border border-white/20 bg-white/95 p-8 shadow-premium backdrop-blur">
          <LoginFormSearchParamsBoundary searchParams={searchParams} />
        </div>

        <p className="mt-6 text-center text-xs text-white/70">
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
