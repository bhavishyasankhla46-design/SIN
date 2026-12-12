import type { Metadata } from "next";
import { AuthFormShell } from "@/components/auth/AuthFormShell";
import { CatalogUnavailableState } from "@/components/product";
import {
  getMissingSupabasePublicVars,
  isSupabaseConfigured,
} from "@/lib/supabase/env";
import { RegisterForm } from "./RegisterForm";

export const metadata: Metadata = {
  title: "Create Account",
  description: "Register a VELZORA customer account.",
};

export default function RegisterPage() {
  const configured = isSupabaseConfigured();

  return (
    <AuthFormShell
      breadcrumbLabel="Register"
      eyebrow="Customer Registration"
      title="Create Account"
      subtitle="Join VELZORA to save delivery addresses, wishlist pieces, and manage your orders."
    >
      {!configured ? (
        <CatalogUnavailableState
          compact
          title="Registration Requires Supabase"
          message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local to enable customer registration."
          missingVars={getMissingSupabasePublicVars()}
        />
      ) : (
        <RegisterForm />
      )}
    </AuthFormShell>
  );
}
