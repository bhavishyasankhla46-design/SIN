import * as React from "react";
import type { Metadata } from "next";
import { AuthFormShell } from "@/components/auth/AuthFormShell";
import { CatalogUnavailableState } from "@/components/product";
import { SkeletonText } from "@/components/ui";
import { getMissingSupabasePublicVars, isSupabaseConfigured } from "@/lib/supabase/env";
import { LoginForm } from "./LoginForm";

export const metadata: Metadata = {
  title: "Sign In",
  description: "Sign in to your VELZORA customer account.",
};

export default function LoginPage() {
  const configured = isSupabaseConfigured();

  return (
    <AuthFormShell
      breadcrumbLabel="Sign In"
      eyebrow="Customer Account"
      title="Welcome Back"
      subtitle="Sign in to manage your profile, saved Indian addresses, and preferences."
    >
      {!configured ? (
        <CatalogUnavailableState
          compact
          title="Auth Requires Supabase"
          message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local to enable customer sign-in."
          missingVars={getMissingSupabasePublicVars()}
        />
      ) : (
        <React.Suspense fallback={<SkeletonText lines={4} />}>
          <LoginForm />
        </React.Suspense>
      )}
    </AuthFormShell>
  );
}
