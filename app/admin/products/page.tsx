import * as React from "react";
import type { Metadata } from "next";
import {
  AdminProductsClient,
  type AdminCategoryOption,
  type AdminProductRow,
} from "@/components/admin/AdminProductsClient";
import { Skeleton } from "@/components/ui";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const metadata: Metadata = {
  title: "Admin Products",
};

async function AdminProductsLoader() {
  const admin = await guardAdminPage();
  if (!admin) return null;

  const supabaseAdmin = createSupabaseAdminClient();

  const [{ data: catRows }, { data: prodRows }] = await Promise.all([
    supabaseAdmin
      .from("categories")
      .select("id, name, parent_id")
      .order("sort_order", { ascending: true }),
    supabaseAdmin
      .from("products")
      .select(
        `
        id, name, slug, brand, category_id, subcategory_id,
        short_description, description, price, original_price,
        hsn_code, gst_rate_percent, badge, collections,
        is_trending, is_active, is_demo,
        product_images ( url, alt_text, is_primary, sort_order ),
        product_variants (
          id, sku, size, color,
          inventory ( quantity )
        )
      `
      )
      .order("created_at", { ascending: false }),
  ]);

  const categories: AdminCategoryOption[] = (catRows ?? []).map((c) => ({
    id: c.id,
    name: c.name,
    parentId: c.parent_id,
  }));

  const products: AdminProductRow[] = (prodRows ?? []).map((p) => {
    const imgs = (
      (p.product_images ?? []) as {
        url: string;
        alt_text: string;
        is_primary: boolean;
        sort_order: number;
      }[]
    ).sort((a, b) => Number(b.is_primary) - Number(a.is_primary) || a.sort_order - b.sort_order);

    const vars = (
      (p.product_variants ?? []) as unknown as {
        id: string;
        sku: string;
        size: string;
        color: string;
        inventory: { quantity: number } | { quantity: number }[] | null;
      }[]
    ).map((v) => {
      const inv = Array.isArray(v.inventory) ? v.inventory[0] : v.inventory;
      return {
        id: v.id,
        sku: v.sku,
        size: v.size,
        color: v.color,
        stock: inv?.quantity ?? 0,
      };
    });

    return {
      id: p.id,
      name: p.name,
      slug: p.slug,
      brand: p.brand,
      categoryId: p.category_id,
      subcategoryId: p.subcategory_id,
      shortDescription: p.short_description,
      description: p.description,
      price: Number(p.price),
      originalPrice:
        p.original_price !== null ? Number(p.original_price) : null,
      hsnCode: p.hsn_code,
      gstRatePercent: Number(p.gst_rate_percent),
      badge: p.badge,
      collections: (p.collections as string[]) ?? [],
      isTrending: Boolean(p.is_trending),
      isActive: Boolean(p.is_active),
      isDemo: Boolean(p.is_demo),
      imageUrl: imgs[0]?.url ?? "/images/products/atelier-coat.jpg",
      imageAlt: imgs[0]?.alt_text ?? p.name,
      variants: vars,
    };
  });

  return (
    <div className="flex flex-col gap-6">
      <div className="border-b border-beige pb-4">
        <h1 className="font-display text-3xl font-medium text-charcoal">
          Products & Variants
        </h1>
        <p className="mt-1 text-sm text-muted-brown">
          Add, edit, or deactivate catalogue products, manage pricing & GST
          rates, and upload product photos safely to Supabase Storage.
        </p>
      </div>

      <AdminProductsClient products={products} categories={categories} />
    </div>
  );
}

export default function AdminProductsPage() {
  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminProductsLoader />
    </React.Suspense>
  );
}
