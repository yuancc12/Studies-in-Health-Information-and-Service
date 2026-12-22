import type { ResearchSessionResponse, StaffChatResponse } from "./types";

/**
 * Client-side API calls go through same-origin `/api/proxy/*` so the JWT
 * stays in the httpOnly cookie and is never exposed to browser JS.
 * Server-side callers should talk to FastAPI directly via `API_BASE_SERVER`
 * from `lib/session.ts`.
 */
export const API_BASE = "/api/proxy";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, text || res.statusText);
  }
  return (await res.json()) as T;
}

export function startResearch(task: string, opts?: { model?: string; max_steps?: number }) {
  return post<ResearchSessionResponse>("/research", {
    task,
    model: opts?.model,
    max_steps: opts?.max_steps,
  });
}

export function sendStaffChat(message: string) {
  return post<StaffChatResponse>("/chat/staff", { message });
}

export interface RouteDecision {
  mode: "direct" | "research";
  reason: string;
}

export function decideRoute(message: string) {
  return post<RouteDecision>("/chat/decide", { message });
}

export function researchStreamUrl(sessionId: string) {
  return `${API_BASE}/research/${encodeURIComponent(sessionId)}/stream`;
}

export async function logout() {
  await fetch("/api/auth/logout", { method: "POST" });
}
