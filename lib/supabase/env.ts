export type SupabaseErrorCode =
  | "SUPABASE_NOT_CONFIGURED"
  | "SUPABASE_ADMIN_NOT_CONFIGURED"
  | "SUPABASE_QUERY_FAILED";

export class SupabaseConfigError extends Error {
  readonly code: SupabaseErrorCode;
  readonly missingVars: string[];

  constructor(
    code: SupabaseErrorCode,
    message: string,
    missingVars: string[] = []
  ) {
    super(message);
    this.name = "SupabaseConfigError";
    this.code = code;
    this.missingVars = missingVars;
  }
}

export function isSupabaseError(error: unknown): error is SupabaseConfigError {
  return (
    error instanceof SupabaseConfigError ||
    (typeof error === "object" &&
      error !== null &&
      "name" in error &&
      (error as { name?: string }).name === "SupabaseConfigError")
  );
}

function isRealValue(value: string | undefined, placeholderMarker: string): boolean {
  if (!value) return false;
  const trimmed = value.trim();
  if (!trimmed) return false;
  return !trimmed.includes(placeholderMarker);
}

export function getMissingSupabasePublicVars(): string[] {
  const missing: string[] = [];
  if (
    !isRealValue(
      process.env.NEXT_PUBLIC_SUPABASE_URL,
      "your-project-ref.supabase.co"
    )
  ) {
    missing.push("NEXT_PUBLIC_SUPABASE_URL");
  }
  if (
    !isRealValue(
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY,
      "your-supabase-anon-key"
    )
  ) {
    missing.push("NEXT_PUBLIC_SUPABASE_ANON_KEY");
  }
  return missing;
}

export function isSupabaseConfigured(): boolean {
  return getMissingSupabasePublicVars().length === 0;
}

export function getSupabasePublicEnv(): { url: string; anonKey: string } {
  const missing = getMissingSupabasePublicVars();
  if (missing.length > 0) {
    throw new SupabaseConfigError(
      "SUPABASE_NOT_CONFIGURED",
      `Supabase is not configured. Add ${missing.join(", ")} to .env.local (see docs/SUPABASE_SETUP.md).`,
      missing
    );
  }

  return {
    url: process.env.NEXT_PUBLIC_SUPABASE_URL!.trim(),
    anonKey: process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!.trim(),
  };
}

export function getSupabaseAdminEnv(): {
  url: string;
  serviceRoleKey: string;
} {
  if (typeof window !== "undefined") {
    throw new Error(
      "Security violation: Supabase admin env cannot be accessed in client code."
    );
  }

  const { url } = getSupabasePublicEnv();
  const serviceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

  if (!isRealValue(serviceRoleKey, "your-supabase-service-role-key")) {
    throw new SupabaseConfigError(
      "SUPABASE_ADMIN_NOT_CONFIGURED",
      "SUPABASE_SERVICE_ROLE_KEY is missing in server environment.",
      ["SUPABASE_SERVICE_ROLE_KEY"]
    );
  }

  return {
    url,
    serviceRoleKey: serviceRoleKey!.trim(),
  };
}
