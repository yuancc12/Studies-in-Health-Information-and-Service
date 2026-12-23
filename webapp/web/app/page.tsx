import { getSession } from "@/lib/session";
import { HomeClient } from "./home-client";

export default async function Page() {
  const session = await getSession();
  const isSuperAdmin = session?.role === "super_admin";
  return <HomeClient isSuperAdmin={isSuperAdmin} />;
}
