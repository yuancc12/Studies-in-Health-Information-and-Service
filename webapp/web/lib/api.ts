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

export interface FeatureContribution {
  feature: string;
  label: string;
  contribution: number;
  value: number;
  median: number;
  direction: "positive" | "negative";
}

export interface XaiExplanation {
  summary: string;
  risk_drivers: string[];
  protective_factors: string[];
  recommendation: string;
  patient_friendly: string;
  error?: string;
}

export interface ExplainResponse extends ScoreResponse {
  all_contributions: FeatureContribution[];
  baseline_logodds: number;
  intercept: number;
  explanation: XaiExplanation;
}

export function explainRisk(
  values: Record<string, number>,
  sensitivity = 0.80,
): Promise<ExplainResponse> {
  return post<ExplainResponse>("/risk/explain", { values, sensitivity });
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

// ─── Patient-bound risk scores ────────────────────────────────────────────────

export interface PatientRiskEntry {
  score_id: number;
  patient_id: number;
  risk_score: number;
  tier: "high" | "medium" | "low";
  sensitivity: number;
  drivers: Array<{ feature: string; label: string; contribution: number }>;
  created_at: string | null;
}

export function computePatientRisk(
  patientId: string | number,
  values: Record<string, number>,
  sensitivity = 0.80,
): Promise<ScoreResponse & PatientRiskEntry> {
  return post<ScoreResponse & PatientRiskEntry>(
    `/patients/${patientId}/risk`,
    { values, sensitivity },
  );
}

export async function getPatientRiskHistory(
  patientId: string | number,
  limit = 20,
): Promise<PatientRiskEntry[]> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/risk?limit=${limit}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, text || res.statusText);
  }
  return (await res.json()) as PatientRiskEntry[];
}

// ─── Diagnoses ────────────────────────────────────────────────────────────────

export interface DiagnosisRow {
  dx_id: number;
  patient_id: number;
  icd10_code: string;
  icd10_desc: string;
  dx_type: "active" | "resolved" | "suspected" | "history";
  onset_date?: string | null;
  resolved_date?: string | null;
  notes?: string | null;
  recorded_by?: number | null;
  created_at?: string | null;
}

export async function listDiagnoses(patientId: string | number): Promise<DiagnosisRow[]> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/diagnoses`, { cache: "no-store" });
  if (!res.ok) { const t = await res.text().catch(() => ""); throw new ApiError(res.status, t || res.statusText); }
  return (await res.json()) as DiagnosisRow[];
}

export function createDiagnosis(
  patientId: string | number,
  body: { icd10_code: string; icd10_desc: string; dx_type?: string; onset_date?: string | null; notes?: string | null }
): Promise<{ ok: boolean; dx_id?: number }> {
  return post(`/patients/${patientId}/diagnoses`, body);
}

export async function updateDiagnosis(
  patientId: string | number,
  dxId: number,
  body: { dx_type?: string; resolved_date?: string | null; notes?: string | null }
): Promise<{ ok: boolean }> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/diagnoses/${dxId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) { const t = await res.text().catch(() => ""); throw new ApiError(res.status, t || res.statusText); }
  return (await res.json()) as { ok: boolean };
}

export async function deleteDiagnosis(
  patientId: string | number,
  dxId: number
): Promise<{ ok: boolean }> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/diagnoses/${dxId}`, { method: "DELETE" });
  if (!res.ok) { const t = await res.text().catch(() => ""); throw new ApiError(res.status, t || res.statusText); }
  return (await res.json()) as { ok: boolean };
}

// ─── Deterioration signal ─────────────────────────────────────────────────────

export interface DeteriorationSignal {
  signal: "attention" | "normal" | "unknown";
  level: 0 | 1 | 2 | 3;
  key_findings: string[];
  suggested_action: string;
  last_contact_days: number | null;
  contact_overdue: boolean;
  recommended_contact_days: number;
  analyzed_at: string;
  error?: string | null;
}

export function analyzePatient(patientId: string | number): Promise<DeteriorationSignal> {
  return post<DeteriorationSignal>(`/patients/${patientId}/analyze`, {});
}

// ─── Batch risk ───────────────────────────────────────────────────────────────

export interface BatchRiskResult {
  processed: number;
  high: number;
  medium: number;
  low: number;
  errors: number;
}

export function batchRisk(): Promise<BatchRiskResult> {
  return post<BatchRiskResult>("/patients/batch-risk", {});
}
