import "server-only";
import { cookies } from "next/headers";

export const AUTH_COOKIE = "auth_token";
export const API_BASE_SERVER =
  process.env.API_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Role = "super_admin" | "admin" | "staff";

export interface User {
  user_id: string;
  username: string;
  role: Role;
  display_name: string;
}

/**
 * Read the httpOnly auth_token cookie and resolve the current user by calling
 * the FastAPI `/api/auth/me` endpoint. Returns null if no cookie or 401.
 * Safe to use in server components, server actions, and route handlers.
 */
export async function getSession(): Promise<User | null> {
  const store = await cookies();
  const token = store.get(AUTH_COOKIE)?.value;
  if (!token) return null;

  try {
    const res = await fetch(`${API_BASE_SERVER}/api/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      // never cache — session is per-request
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.json()) as User;
  } catch {
    return null;
  }
}

/** Read the raw bearer token server-side (for proxying to FastAPI). */
export async function getAuthToken(): Promise<string | null> {
  const store = await cookies();
  return store.get(AUTH_COOKIE)?.value ?? null;
}

export const ROLE_LABEL: Record<Role, string> = {
  super_admin: "超級管理員",
  admin: "管理員",
  staff: "值班人員",
};
