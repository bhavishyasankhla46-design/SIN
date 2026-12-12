import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { AuthFormShell } from "@/components/auth/AuthFormShell";
import { CatalogUnavailableState } from "@/components/product";
import { SkeletonText } from "@/components/ui";
import {
  getMissingSupabasePublicVars,
  isSupabaseConfigured,
} from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { ResetPasswordForm } from "./ResetPasswordForm";

export const metadata: Metadata = {
  title: "Set New Password",
  description: "Choose a new password for your VELZORA account.",
};

async function ResetPasswordLoader() {
  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return (
      <div className="flex flex-col gap-4 text-sm text-muted-brown">
        <p>
          Your recovery link has expired or no active session was found. Request
          a fresh password reset link below.
        </p>
        <Link
          href="/auth/forgot-password"
          className="inline-flex h-11 w-full items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90"
        >
          Request New Reset Link
        </Link>
      </div>
    );
  }

  return <ResetPasswordForm />;
}

export default function ResetPasswordPage() {
  const configured = isSupabaseConfigured();

  return (
    <AuthFormShell
      breadcrumbLabel="Set New Password"
      eyebrow="Account Security"
      title="Choose New Password"
      subtitle="Enter a strong new password for your VELZORA customer account."
    >
      {!configured ? (
        <CatalogUnavailableState
          compact
          title="Password Reset Requires Supabase"
          message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local."
          missingVars={getMissingSupabasePublicVars()}
        />
      ) : (
        <React.Suspense fallback={<SkeletonText lines={3} />}>
          <ResetPasswordLoader />
        </React.Suspense>
      )}
    </AuthFormShell>
  );
}
