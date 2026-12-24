import { Users } from "lucide-react";
import { API_BASE_SERVER, getAuthToken, getSession } from "@/lib/session";
import { PatientsClient } from "./patients-client";

export const metadata = { title: "病患中心 · HealthAgent" };

type StatusFilter = "all" | "active" | "inactive";

function normalizeStatus(v: string | undefined): StatusFilter {
  return v === "active" || v === "inactive" ? v : "all";
}

type TierFilter = "all" | "high" | "medium" | "low" | "unassessed";

function normalizeTier(v: string | undefined): TierFilter {
  return v === "high" || v === "medium" || v === "low" || v === "unassessed" ? v : "all";
}

export default async function PatientsPage({
  searchParams,
}: {
  searchParams?: Promise<{ q?: string; status?: string; tier?: string }>;
}) {
  const sp = (await searchParams) ?? {};
  const q = (sp.q ?? "").trim();
  const status = normalizeStatus(sp.status);
  const tier = normalizeTier(sp.tier);

  const user = await getSession();
  const canCreate = user ? user.role !== "staff" : false;

  const token = await getAuthToken();
  let patients: unknown[] = [];
  if (token) {
    const params: Record<string, string> = { q, status };
    if (tier !== "all") params.tier = tier;
    const qs = new URLSearchParams(params).toString();
    try {
      const res = await fetch(`${API_BASE_SERVER}/api/patients?${qs}`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data)) patients = data;
      }
    } catch {
      // fall through — client renders empty state
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex items-start justify-between gap-4">
        <div>
          <div className="mb-1 inline-flex items-center gap-2">
            <Users className="h-5 w-5 text-navy-600" />
            <span className="font-display text-sm font-semibold uppercase tracking-wider text-navy-600">
              Patient Hub
            </span>
          </div>
          <h1 className="font-display text-3xl font-bold text-foreground">病患中心</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            個案管理 · 搜尋 · 指派與狀態追蹤。
          </p>
        </div>
      </header>

      <PatientsClient
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        patients={patients as any}
        initialQ={q}
        initialStatus={status}
        initialTier={tier}
        canCreate={canCreate}
      />
    </div>
  );
}
