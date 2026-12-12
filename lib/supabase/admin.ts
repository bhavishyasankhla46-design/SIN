import "server-only";

import { createClient } from "@supabase/supabase-js";
import { getSupabaseAdminEnv } from "./env";

/**
 * SERVER-ONLY Supabase admin client using SUPABASE_SERVICE_ROLE_KEY.
 * Bypasses RLS — use strictly in trusted server routes, webhooks, and admin tasks.
 */
export function createSupabaseAdminClient() {
  if (typeof window !== "undefined") {
    throw new Error(
      "Security violation: createSupabaseAdminClient cannot run in the browser."
    );
  }

  const { url, serviceRoleKey } = getSupabaseAdminEnv();

  return createClient(url, serviceRoleKey, {
    auth: {
      autoRefreshToken: false,
      persistSession: false,
    },
  });
}
