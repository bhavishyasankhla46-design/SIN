import * as React from "react";
import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AccountDashboardClient } from "@/components/account/AccountDashboardClient";
import { CatalogUnavailableState } from "@/components/product";
import { Breadcrumbs, Skeleton } from "@/components/ui";
import {
  getMissingSupabasePublicVars,
  isSupabaseConfigured,
} from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import type { UserAddress, UserProfile, UserRole } from "@/types";

export const metadata: Metadata = {
  title: "My Account",
  description: "Manage your VELZORA profile, password, and saved Indian addresses.",
};

async function AccountContentLoader() {
  if (!isSupabaseConfigured()) {
    return (
      <CatalogUnavailableState
        title="Customer Accounts Require Supabase"
        message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local to enable customer profiles and saved addresses."
        missingVars={getMissingSupabasePublicVars()}
      />
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/auth/login?next=/account");
  }

  const [{ data: profileRow }, { data: addressRows }] = await Promise.all([
    supabase
      .from("profiles")
      .select(
        "id, email, full_name, phone, role, preferred_currency, preferred_locale, country_code"
      )
      .eq("id", user.id)
      .maybeSingle(),
    supabase
      .from("addresses")
      .select(
        "id, user_id, label, full_name, phone, line1, line2, landmark, city, state, postal_code, country_code, gstin, is_default"
      )
      .eq("user_id", user.id)
      .order("is_default", { ascending: false })
      .order("created_at", { ascending: false }),
  ]);

  const profile: UserProfile = {
    id: user.id,
    email: profileRow?.email ?? user.email ?? "",
    fullName:
      profileRow?.full_name ??
      (user.user_metadata?.full_name as string | undefined) ??
      "",
    phone:
      profileRow?.phone ??
      (user.user_metadata?.phone as string | undefined) ??
      "",
    role: (profileRow?.role as UserRole | undefined) ?? "customer",
    preferredCurrency: "INR",
    preferredLocale: profileRow?.preferred_locale ?? "en-IN",
    countryCode: profileRow?.country_code ?? "IN",
    emailVerified: Boolean(user.email_confirmed_at),
  };

  const addresses: UserAddress[] = (addressRows ?? []).map((row) => ({
    id: row.id,
    userId: row.user_id,
    label: row.label,
    fullName: row.full_name,
    phone: row.phone,
    line1: row.line1,
    line2: row.line2 ?? "",
    landmark: row.landmark ?? "",
    city: row.city,
    state: row.state,
    postalCode: row.postal_code,
    countryCode: row.country_code,
    gstin: row.gstin ?? "",
    isDefault: row.is_default,
  }));

  return <AccountDashboardClient profile={profile} addresses={addresses} />;
}

export default function AccountPage() {
  return (
    <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Breadcrumbs
        items={[{ label: "Home", href: "/" }, { label: "My Account" }]}
      />

      <React.Suspense
        fallback={
          <div className="mt-8 flex flex-col gap-6">
            <Skeleton className="h-28 w-full" rounded="card" />
            <div className="grid gap-6 lg:grid-cols-2">
              <Skeleton className="h-72 w-full" rounded="card" />
              <Skeleton className="h-72 w-full" rounded="card" />
            </div>
          </div>
        }
      >
        <AccountContentLoader />
      </React.Suspense>
    </main>
  );
}
