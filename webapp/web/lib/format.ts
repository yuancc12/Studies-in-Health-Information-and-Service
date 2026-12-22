// Deterministic date formatter pinned to UTC+8 (Asia/Taipei, no DST).
// Built from UTC Date methods so SSR (Node ICU) and CSR (browser ICU) produce
// byte-identical output. Avoids toLocaleString, which can vary subtly between
// runtimes even for the same locale and causes React hydration mismatches.

const TPE_OFFSET_MS = 8 * 60 * 60 * 1000;

function toTpe(value: string | null | undefined): Date | null {
  if (!value) return null;
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return null;
  return new Date(d.getTime() + TPE_OFFSET_MS);
}

export function formatDateTime(
  value: string | null | undefined,
  fallback = "—",
): string {
  const tz = toTpe(value);
  if (!tz) return typeof value === "string" && value ? value : fallback;
  const y = tz.getUTCFullYear();
  const m = String(tz.getUTCMonth() + 1).padStart(2, "0");
  const day = String(tz.getUTCDate()).padStart(2, "0");
  const h = String(tz.getUTCHours()).padStart(2, "0");
  const min = String(tz.getUTCMinutes()).padStart(2, "0");
  return `${y}/${m}/${day} ${h}:${min}`;
}

export function formatDate(
  value: string | null | undefined,
  fallback = "—",
): string {
  const tz = toTpe(value);
  if (!tz) return typeof value === "string" && value ? value : fallback;
  const y = tz.getUTCFullYear();
  const m = String(tz.getUTCMonth() + 1).padStart(2, "0");
  const day = String(tz.getUTCDate()).padStart(2, "0");
  return `${y}/${m}/${day}`;
}
