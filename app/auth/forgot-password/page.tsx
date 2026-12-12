import type { Metadata } from "next";
import { AuthFormShell } from "@/components/auth/AuthFormShell";
import { CatalogUnavailableState } from "@/components/product";
import {
  getMissingSupabasePublicVars,
  isSupabaseConfigured,
} from "@/lib/supabase/env";
import { ForgotPasswordForm } from "./ForgotPasswordForm";

export const metadata: Metadata = {
  title: "Forgot Password",
  description: "Request a password reset link for your VELZORA account.",
};

export default function ForgotPasswordPage() {
  const configured = isSupabaseConfigured();

  return (
    <AuthFormShell
      breadcrumbLabel="Forgot Password"
      eyebrow="Account Recovery"
      title="Reset Password"
      subtitle="Enter the email associated with your account and we will send a secure reset link."
    >
      {!configured ? (
        <CatalogUnavailableState
          compact
          title="Recovery Requires Supabase"
          message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local."
          missingVars={getMissingSupabasePublicVars()}
        />
      ) : (
        <ForgotPasswordForm />
      )}
    </AuthFormShell>
  );
}
