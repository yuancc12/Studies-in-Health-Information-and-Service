import { NextResponse } from "next/server";
import { AUTH_COOKIE, API_BASE_SERVER } from "@/lib/session";

// 8 hours — matches token expiry expected by backend
const COOKIE_MAX_AGE = 60 * 60 * 8;

export async function POST(req: Request) {
  let body: { username?: string; password?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "無效的請求內容" }, { status: 400 });
  }
  const { username, password } = body;
  if (!username || !password) {
    return NextResponse.json(
      { error: "請輸入帳號與密碼" },
      { status: 400 }
    );
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${API_BASE_SERVER}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { error: "無法連線至驗證伺服器，請確認後端已啟動。" },
      { status: 502 }
    );
  }

  const text = await upstream.text();
  if (!upstream.ok) {
    let msg = "帳號或密碼錯誤";
    try {
      const j = JSON.parse(text);
      if (typeof j?.detail === "string") msg = j.detail;
    } catch {
      /* ignore */
    }
    return NextResponse.json({ error: msg }, { status: upstream.status });
  }

  let data: {
    access_token: string;
    token_type: string;
    user: { user_id: string; username: string; role: string; display_name: string };
  };
  try {
    data = JSON.parse(text);
  } catch {
    return NextResponse.json(
      { error: "後端回應格式異常" },
      { status: 502 }
    );
  }

  const res = NextResponse.json({ user: data.user });
  res.cookies.set(AUTH_COOKIE, data.access_token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: COOKIE_MAX_AGE,
  });
  return res;
}
