import { NextRequest, NextResponse } from "next/server";
import { API_BASE_SERVER, getAuthToken } from "@/lib/session";

// Methods proxied to the FastAPI backend. Preserves body, headers (minus host/cookie),
// and attaches Authorization: Bearer <token> from the httpOnly cookie.
async function proxy(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const token = await getAuthToken();
  if (!token) {
    return NextResponse.json({ error: "未登入" }, { status: 401 });
  }

  const { path } = await ctx.params;
  const subpath = (path ?? []).join("/");
  const search = req.nextUrl.search;
  const target = `${API_BASE_SERVER}/api/${subpath}${search}`;

  const headers = new Headers();
  // forward safe-ish headers
  const ct = req.headers.get("content-type");
  if (ct) headers.set("content-type", ct);
  const accept = req.headers.get("accept");
  if (accept) headers.set("accept", accept);
  headers.set("authorization", `Bearer ${token}`);

  const method = req.method.toUpperCase();
  const init: RequestInit = { method, headers, cache: "no-store" };
  if (method !== "GET" && method !== "HEAD") {
    // pass the raw body through
    init.body = await req.arrayBuffer();
  }

  let upstream: Response;
  try {
    upstream = await fetch(target, init);
  } catch {
    return NextResponse.json(
      { error: "無法連線至後端" },
      { status: 502 }
    );
  }

  // Stream the upstream body back (works for SSE and JSON alike).
  const respHeaders = new Headers();
  upstream.headers.forEach((v, k) => {
    // skip hop-by-hop
    if (["content-encoding", "transfer-encoding", "connection"].includes(k.toLowerCase())) return;
    respHeaders.set(k, v);
  });
  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers: respHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
