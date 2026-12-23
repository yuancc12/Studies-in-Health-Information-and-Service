import { BarChart3 } from "lucide-react";
import { API_BASE_SERVER, getAuthToken } from "@/lib/session";
import { RiskClient } from "./risk-client";

export const metadata = { title: "住院風險評估 · HealthAgent" };

export default async function RiskPage() {
  const token = await getAuthToken();
  let modelCard: Record<string, unknown> | null = null;
  if (token) {
    try {
      const res = await fetch(`${API_BASE_SERVER}/api/risk/model_card`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      if (res.ok) modelCard = await res.json();
    } catch {
      // fall through — client renders error state
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <div className="mb-1 inline-flex items-center gap-2">
          <BarChart3 className="h-5 w-5 text-navy-600" />
          <span className="font-display text-sm font-semibold uppercase tracking-wider text-navy-600">
            Risk Assessment
          </span>
        </div>
        <h1 className="font-display text-3xl font-bold text-foreground">
          住院風險評估
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          慢性病患者 12 個月內住院風險分層工具。
        </p>
      </header>

      <RiskClient modelCard={modelCard} />
    </div>
  );
}
