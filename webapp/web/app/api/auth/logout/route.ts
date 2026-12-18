import { NextResponse } from "next/server";
import { AUTH_COOKIE, API_BASE_SERVER, getAuthToken } from "@/lib/session";

export async function POST() {
  const token = await getAuthToken();
  // Best-effort: notify backend; ignore failures.
  if (token) {
    try {
      await fetch(`${API_BASE_SERVER}/api/auth/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
    } catch {
      /* ignore */
    }
  }
  const res = NextResponse.json({ ok: true });
  res.cookies.set(AUTH_COOKIE, "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
  return res;
}
