import { UserCog } from "lucide-react";
import { getSession, getAuthToken, API_BASE_SERVER } from "@/lib/session";
import { AccessDenied } from "@/components/access-denied";
import { UsersClient, type User } from "./users-client";

export const metadata = { title: "使用者管理 · HealthAgent" };

export default async function UsersPage() {
  const user = await getSession();
  if (!user || user.role !== "super_admin") {
    return <AccessDenied message="使用者管理僅限超級管理員存取。" />;
  }

  const token = await getAuthToken();
  let initialUsers: User[] = [];
  let loadError: string | null = null;
  try {
    const res = await fetch(`${API_BASE_SERVER}/api/users`, {
      headers: { Authorization: `Bearer ${token ?? ""}` },
      cache: "no-store",
    });
    if (res.ok) {
      const data = (await res.json()) as { items: User[] };
      initialUsers = data.items ?? [];
    } else {
      loadError = `載入使用者清單失敗 (HTTP ${res.status})`;
    }
  } catch {
    loadError = "無法連線後端服務。";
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
      </header>

      <UsersClient initialUsers={initialUsers} initialError={loadError} />
    </div>
  );
}
