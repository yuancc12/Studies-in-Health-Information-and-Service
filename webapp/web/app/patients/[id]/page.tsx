import Link from "next/link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ChevronLeft } from "lucide-react";

export default async function PatientDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <div className="space-y-6">
      <Link
        href="/patients"
        className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ChevronLeft className="h-4 w-4" />
        返回病患中心
      </Link>

      <header className="flex items-center justify-between">
        <div>
          <div className="font-display text-sm uppercase tracking-wider text-navy-600">
            Patient
          </div>
          <h1 className="font-display text-3xl font-bold text-foreground">
            個案 #{id}
          </h1>
        </div>
        <Badge variant="gold">開發中</Badge>
      </header>

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">總覽</TabsTrigger>
          <TabsTrigger value="chat">對話記錄</TabsTrigger>
          <TabsTrigger value="alerts">預警</TabsTrigger>
          <TabsTrigger value="brief">交班簡報</TabsTrigger>
        </TabsList>

        {["overview", "chat", "alerts", "brief"].map((t) => (
          <TabsContent key={t} value={t} className="mt-4">
            <Card>
              <CardHeader>
                <CardTitle className="capitalize">{t}</CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">
                此分頁內容開發中，將由後端 `/api/patients/{id}` 相關端點提供資料。
              </CardContent>
            </Card>
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}
