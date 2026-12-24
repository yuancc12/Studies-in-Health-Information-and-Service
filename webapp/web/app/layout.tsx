import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { Sidebar } from "@/components/sidebar";
import { getSession } from "@/lib/session";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "健康管理 AI 助手 · HealthAgent",
  description: "繁體中文健康管理 AI 研究平台 — 三位 AI 代理協同搜尋權威醫療資源並產出專業報告。",
};

export default async function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const user = await getSession();

  return (
    <html lang="zh-Hant" suppressHydrationWarning>
      <body className={`${inter.variable} font-sans`}>
        {user ? (
          <div
            className="flex min-h-screen"
            style={{
              backgroundImage: "url('/mountains.svg')",
              backgroundAttachment: "fixed",
              backgroundPosition: "bottom center",
              backgroundSize: "100% auto",
              backgroundRepeat: "no-repeat",
            }}
          >
            <Sidebar user={user} />
            <main className="flex-1 overflow-x-hidden">
              <div className="mx-auto max-w-6xl px-6 py-8 md:px-10 md:py-10">
                {children}
              </div>
            </main>
          </div>
        ) : (
          // Unauthenticated — login page renders its own full-screen layout.
          children
        )}
      </body>
    </html>
  );
}
