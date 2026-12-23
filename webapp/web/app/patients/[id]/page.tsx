import Link from "next/link";
import { ChevronLeft } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { API_BASE_SERVER, getAuthToken, getSession } from "@/lib/session";
import { PatientDetailClient, type PatientRow } from "./patient-client";

export const metadata = { title: "個案詳情 · HealthAgent" };

function BackLink() {
  return (
    <Link
      href="/patients"
      className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
    >
      <ChevronLeft className="h-4 w-4" />
      返回病患中心
    </Link>
  );
}

function AccessDenied({ id }: { id: string }) {
  return (
    <div className="space-y-6">
      <BackLink />
      <header>
        <div className="font-display text-sm uppercase tracking-wider text-navy-600">
          Patient
        </div>
        <h1 className="font-display text-3xl font-bold text-foreground">
          個案 #{id}
        </h1>
      </header>
      <Card>
        <CardHeader>
          <CardTitle>無檢視權限</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          您目前未被指派此個案，且不具備管理員權限。如需存取請聯絡管理者。
        </CardContent>
      </Card>
    </div>
  );
}

function NotFoundCard({ id }: { id: string }) {
  return (
    <div className="space-y-6">
      <BackLink />
      <header>
        <div className="font-display text-sm uppercase tracking-wider text-navy-600">
          Patient
        </div>
        <h1 className="font-display text-3xl font-bold text-foreground">
          個案 #{id}
        </h1>
      </header>
      <Card>
        <CardHeader>
          <CardTitle>找不到病患</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          此個案不存在，或已被刪除。請返回病患中心重新選擇。
        </CardContent>
      </Card>
    </div>
  );
}

function UnauthenticatedCard() {
  return (
    <div className="space-y-6">
      <BackLink />
      <Card>
        <CardHeader>
          <CardTitle>未登入</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          請先登入以檢視個案資料。
        </CardContent>
      </Card>
    </div>
  );
}

export default async function PatientDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const [token, session] = await Promise.all([getAuthToken(), getSession()]);

  if (!token) {
    return <UnauthenticatedCard />;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE_SERVER}/api/patients/${id}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    return <NotFoundCard id={id} />;
  }

  if (res.status === 403) return <AccessDenied id={id} />;
  if (res.status === 404) return <NotFoundCard id={id} />;
  if (!res.ok) return <NotFoundCard id={id} />;

  const data = (await res.json().catch(() => null)) as PatientRow | { error: string } | null;
  if (!data || (data as { error?: string }).error) {
    return <NotFoundCard id={id} />;
  }

  const isSuperAdmin = session?.role === "super_admin";

  return <PatientDetailClient id={id} patient={data as PatientRow} isSuperAdmin={isSuperAdmin} />;
}
