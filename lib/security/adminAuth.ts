import "server-only";

import { isSupabaseConfigured } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export class AdminAuthError extends Error {
  readonly statusCode: 401 | 403 | 503;

  constructor(statusCode: 401 | 403 | 503, message: string) {
    super(message);
    this.name = "AdminAuthError";
    this.statusCode = statusCode;
  }
}

export interface VerifiedAdminSession {
  userId: string;
  email: string;
  fullName: string;
}

/**
 * Strictly verifies an authenticated Supabase user with `profiles.role = 'admin'`.
 * Must be called inside every Admin Server Component, Server Action, and API route.
 */
export async function requireAdminUser(): Promise<VerifiedAdminSession> {
  if (!isSupabaseConfigured()) {
    throw new AdminAuthError(
      503,
      "Supabase is not configured. Add environment variables in .env.local."
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    throw new AdminAuthError(
      401,
      "Authentication required to access admin controls."
    );
  }

  const { data: profile, error } = await supabase
    .from("profiles")
    .select("role, full_name, email")
    .eq("id", user.id)
    .maybeSingle();

  if (error || !profile || profile.role !== "admin") {
    throw new AdminAuthError(
      403,
      "Forbidden: Administrator privileges are required."
    );
  }

  return {
    userId: user.id,
    email: profile.email || user.email || "",
    fullName: profile.full_name || "Admin",
  };
}

/**
 * Safe Server Component guard that calls `requireAdminUser()` and returns `null`
 * on AdminAuthError so `AdminLayout` renders the 503/401/403 screen cleanly during prerender or SSR.
 */
export async function guardAdminPage(): Promise<VerifiedAdminSession | null> {
  try {
    return await requireAdminUser();
  } catch (err) {
    if (err instanceof AdminAuthError) {
      return null;
    }
    throw err;
  }
}
