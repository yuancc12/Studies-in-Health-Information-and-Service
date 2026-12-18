import Link from "next/link";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Users } from "lucide-react";

export const metadata = { title: "病患中心 · HealthAgent" };

export default function PatientsPage() {
  return (
    <div className="space-y-6">
      <header className="flex items-center justify-between">
        <div>
          <div className="mb-1 inline-flex items-center gap-2">
            <Users className="h-5 w-5 text-navy-600" />
            <span className="font-display text-sm font-semibold uppercase tracking-wider text-navy-600">
              Patient Hub
            </span>
          </div>
          <h1 className="font-display text-3xl font-bold text-foreground">病患中心</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            個案管理 · 預警列表 · 交班簡報。資料將由後端 /api/patients 提供。
          </p>
        </div>
        <Badge variant="gold">開發中</Badge>
      </header>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {[1, 2, 3].map((i) => (
          <Link key={i} href={`/patients/${i}`}>
            <Card className="cursor-pointer transition-all hover:-translate-y-0.5 hover:shadow-premium">
              <CardHeader>
                <CardTitle>個案 #{i.toString().padStart(4, "0")}</CardTitle>
                <CardDescription>佔位資料 · 等待 API 串接</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="flex gap-2">
                  <Badge variant="navy">慢性病追蹤</Badge>
                  <Badge variant="outline">待交班</Badge>
                </div>
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>

      <Card>
        <CardContent className="p-8 text-center text-muted-foreground">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-muted">
            🚧
          </div>
          <p className="text-sm">
            完整病患列表、搜尋、篩選介面開發中。將接入 Streamlit 版的 patient_ui.py 資料來源。
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
