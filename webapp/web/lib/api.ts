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

// ─── Risk scoring ────────────────────────────────────────────────────────────

export interface ScoreResponse {
  risk: number;
  tier: "high" | "medium" | "low";
  threshold_used: number;
  target_sensitivity: number;
  expected_ppv_at_threshold: number;
  cohort_base_rate: number;
  drivers: Array<{ feature: string; label: string; contribution: number }>;
}

export function computeRisk(
  values: Record<string, number>,
  sensitivity = 0.80,
): Promise<ScoreResponse> {
  return post<ScoreResponse>("/risk/score", { values, sensitivity });
}

// ─── Documents ───────────────────────────────────────────────────────────────

export interface DocumentRow {
  doc_id: number;
  patient_id: number;
  title: string;
  doc_type: "medical_order" | "lab_result" | "discharge_summary" | "clinical_note" | "other";
  preview?: string | null;
  content?: string | null;
  created_by?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export async function listDocuments(patientId: string | number): Promise<DocumentRow[]> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/documents`, {
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, text || res.statusText);
  }
  return (await res.json()) as DocumentRow[];
}

export async function createDocument(
  patientId: string | number,
  body: { title: string; doc_type: string; content: string }
): Promise<{ ok: boolean; doc_id?: number }> {
  return post(`/patients/${patientId}/documents`, body);
}

export async function deleteDocument(
  patientId: string | number,
  docId: number
): Promise<{ ok: boolean }> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/documents/${docId}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, text || res.statusText);
  }
  return (await res.json()) as { ok: boolean };
}
