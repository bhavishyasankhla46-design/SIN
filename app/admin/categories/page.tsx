import * as React from "react";
import type { Metadata } from "next";
import {
  AdminCategoriesClient,
  type AdminCategoryRow,
} from "@/components/admin/AdminCategoriesClient";
import { Skeleton } from "@/components/ui";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const metadata: Metadata = {
  title: "Admin Categories",
};

async function AdminCategoriesLoader() {
  const admin = await guardAdminPage();
  if (!admin) return null;

  const supabaseAdmin = createSupabaseAdminClient();

  const { data: rows } = await supabaseAdmin
    .from("categories")
    .select(
      "id, parent_id, name, slug, subtitle, description, image_url, sort_order, is_active"
    )
    .order("parent_id", { ascending: true, nullsFirst: true })
    .order("sort_order", { ascending: true });

  const categories: AdminCategoryRow[] = (rows ?? []).map((row) => ({
    id: row.id,
    parentId: row.parent_id,
    name: row.name,
    slug: row.slug,
    subtitle: row.subtitle ?? "",
    description: row.description ?? "",
    imageUrl: row.image_url ?? "",
    sortOrder: row.sort_order,
    isActive: Boolean(row.is_active),
  }));

  return (
    <div className="flex flex-col gap-6">
      <div className="border-b border-beige pb-4">
        <h1 className="font-display text-3xl font-medium text-charcoal">
          Categories & Subcategories
        </h1>
        <p className="mt-1 text-sm text-muted-brown">
          Create or edit top-level departments and subcategories.
        </p>
      </div>

      <AdminCategoriesClient categories={categories} />
    </div>
  );
}

export default function AdminCategoriesPage() {
  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminCategoriesLoader />
    </React.Suspense>
  );
}
