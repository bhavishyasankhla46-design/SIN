import { isSupabaseError, SupabaseConfigError } from "@/lib/supabase/env";

export type SafeCatalogResult<T> =
  | { ok: true; data: T; error: null }
  | { ok: false; data: null; error: SupabaseConfigError };

export async function safeCatalogQuery<T>(
  loader: () => Promise<T>
): Promise<SafeCatalogResult<T>> {
  try {
    const data = await loader();
    return { ok: true, data, error: null };
  } catch (err) {
    if (isSupabaseError(err)) {
      return { ok: false, data: null, error: err };
    }
    const message =
      err instanceof Error
        ? err.message
        : "Unexpected error querying Supabase catalog.";
    return {
      ok: false,
      data: null,
      error: new SupabaseConfigError("SUPABASE_QUERY_FAILED", message),
    };
  }
}
