import { ShieldAlert } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";

export function AccessDenied({
  message = "您沒有存取此頁面的權限。",
}: {
  message?: string;
}) {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
      <div className="mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-red-50 text-red-500">
        <ShieldAlert className="h-7 w-7" />
      </div>
      <div className="font-display text-xs font-semibold uppercase tracking-wider text-red-500">
        403 · Access Denied
      </div>
      <h1 className="mt-2 font-display text-3xl font-bold text-foreground">
        無權限存取
      </h1>
      <p className="mt-2 max-w-md text-sm text-muted-foreground">{message}</p>
      <Link href="/" className="mt-6">
        <Button variant="outline">返回 AI 助手</Button>
      </Link>
    </div>
  );
}
