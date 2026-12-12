import * as React from "react";
import type { Metadata } from "next";
import { AdminBannersClient } from "@/components/admin/AdminBannersClient";
import { Skeleton } from "@/components/ui";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import type { PromoBannerRecord } from "@/types";

export const metadata: Metadata = {
  title: "Admin Promotional Banners",
};

async function AdminBannersLoader() {
  const admin = await guardAdminPage();
  if (!admin) return null;

  const supabaseAdmin = createSupabaseAdminClient();

  const { data: rows, error } = await supabaseAdmin
    .from("promotional_banners")
    .select("*")
    .order("sort_order", { ascending: true });

  const banners: PromoBannerRecord[] = (rows ?? []).map((row) => ({
    id: row.id,
    eyebrow: row.eyebrow,
    title: row.title,
    description: row.description,
    ctaLabel: row.cta_label,
    ctaHref: row.cta_href,
    image: row.image_url,
    imageAlt: row.image_alt,
    theme: row.theme === "light" ? "light" : "dark",
    sortOrder: row.sort_order,
    isActive: Boolean(row.is_active),
    isDemo: Boolean(row.is_demo),
  }));

  return (
    <div className="flex flex-col gap-6">
      <div className="border-b border-beige pb-4">
        <h1 className="font-display text-3xl font-medium text-charcoal">
          Homepage Promotional Banners
        </h1>
        <p className="mt-1 text-sm text-muted-brown">
          Manage the promotional banners displayed on the storefront homepage.
        </p>
      </div>

      {error && (
        <p className="rounded-card border border-warning/40 bg-warning-bg p-4 text-xs text-warning">
          Could not query <code>promotional_banners</code> ({error.message}).
          Ensure <code>supabase/migrations/0005_orders_admin_and_banners.sql</code>{" "}
          has been executed.
        </p>
      )}

      <AdminBannersClient banners={banners} />
    </div>
  );
}

export default function AdminBannersPage() {
  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminBannersLoader />
    </React.Suspense>
  );
}
