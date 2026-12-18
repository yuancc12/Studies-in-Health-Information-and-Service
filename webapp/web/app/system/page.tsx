import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Activity, Cpu, Database } from "lucide-react";
import { getSession } from "@/lib/session";
import { AccessDenied } from "@/components/access-denied";

export const metadata = { title: "系統監控 · HealthAgent" };

export default async function SystemPage() {
  const user = await getSession();
  if (!user || user.role !== "super_admin") {
    return <AccessDenied message="系統監控僅限超級管理員檢視。" />;
  }

  return (
    <div className="space-y-6">
      <header className="flex items-center justify-between">
        <div>
          <div className="mb-1 inline-flex items-center gap-2">
            <Activity className="h-5 w-5 text-navy-600" />
            <span className="font-display text-sm font-semibold uppercase tracking-wider text-navy-600">
              System Monitor
            </span>
          </div>
          <h1 className="font-display text-3xl font-bold text-foreground">系統監控</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            代理活動、資源用量、Webhook 事件日誌。
          </p>
        </div>
        <Badge variant="gold">開發中</Badge>
      </header>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {[
          { icon: Cpu, label: "代理活動", sub: "Agent runtime" },
          { icon: Database, label: "資料流", sub: "DB & events" },
          { icon: Activity, label: "健康檢查", sub: "Uptime probes" },
        ].map(({ icon: Icon, label, sub }) => (
          <Card key={label}>
            <CardHeader>
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-600/10 text-navy-600">
                  <Icon className="h-5 w-5" />
                </div>
                <div>
                  <CardTitle className="text-base">{label}</CardTitle>
                  <CardDescription>{sub}</CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              待接入 `/api/system/*` 端點後呈現即時指標。
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
