import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { UserCog } from "lucide-react";
import { getSession } from "@/lib/session";
import { AccessDenied } from "@/components/access-denied";

export const metadata = { title: "使用者管理 · HealthAgent" };

export default async function UsersPage() {
  const user = await getSession();
  if (!user || user.role !== "super_admin") {
    return <AccessDenied message="使用者管理僅限超級管理員存取。" />;
  }

  return (
    <div className="space-y-6">
      <header className="flex items-center justify-between">
        <div>
          <div className="mb-1 inline-flex items-center gap-2">
            <UserCog className="h-5 w-5 text-navy-600" />
            <span className="font-display text-sm font-semibold uppercase tracking-wider text-navy-600">
              User Management
            </span>
          </div>
          <h1 className="font-display text-3xl font-bold text-foreground">
            使用者管理
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            建立、停用、調整角色權限 — 僅限超級管理員。
          </p>
        </div>
        <Badge variant="gold">開發中</Badge>
      </header>

      <Card>
        <CardHeader>
          <CardTitle>使用者管理 — 開發中</CardTitle>
          <CardDescription>
            此頁面為下一階段開發目標。
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-sm text-muted-foreground">
          <p>預計功能：</p>
          <ul className="ml-5 list-disc space-y-1">
            <li>列表 / 搜尋 / 篩選使用者（分頁）</li>
            <li>建立新帳號、重設密碼、停用 / 復用</li>
            <li>角色指派：super_admin / admin / staff</li>
            <li>最近登入時間、活動記錄</li>
          </ul>
          <p className="pt-2 text-xs italic text-muted-foreground/80">
            TODO: 接入 `/api/users` CRUD 端點後實作。
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
