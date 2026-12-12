"use client";

import { createBrowserClient } from "@supabase/ssr";
import { getSupabasePublicEnv } from "./env";

let browserClient: ReturnType<typeof createBrowserClient> | null = null;

/**
 * Browser Supabase client using only public anon credentials and RLS.
 * Throws SupabaseConfigError when NEXT_PUBLIC_SUPABASE_* env vars are missing.
 */
export function createSupabaseBrowserClient() {
  if (browserClient) return browserClient;
  const { url, anonKey } = getSupabasePublicEnv();
  browserClient = createBrowserClient(url, anonKey);
  return browserClient;
}
