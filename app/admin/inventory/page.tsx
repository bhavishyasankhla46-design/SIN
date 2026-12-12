import * as React from "react";
import type { Metadata } from "next";
import {
  AdminInventoryClient,
  type AdminInventoryRow,
} from "@/components/admin/AdminInventoryClient";
import { Skeleton } from "@/components/ui";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const metadata: Metadata = {
  title: "Admin Inventory",
};

async function AdminInventoryLoader() {
  const admin = await guardAdminPage();
  if (!admin) return null;

  const supabaseAdmin = createSupabaseAdminClient();

  const { data: invRows } = await supabaseAdmin
    .from("inventory")
    .select(
      "variant_id, quantity, low_stock_threshold, product_variants ( sku, size, color, products ( name, brand ) )"
    )
    .order("quantity", { ascending: true });

  const rows: AdminInventoryRow[] = (invRows ?? []).map((row) => {
    const variant = Array.isArray(row.product_variants)
      ? row.product_variants[0]
      : row.product_variants;
    const product = variant?.products
      ? Array.isArray(variant.products)
        ? variant.products[0]
        : variant.products
      : null;

    return {
      variantId: row.variant_id,
      sku: variant?.sku ?? "",
      productName: product?.name ?? "Product",
      brand: product?.brand ?? "",
      size: variant?.size ?? "",
      color: variant?.color ?? "",
      quantity: row.quantity,
      lowStockThreshold: row.low_stock_threshold,
    };
  });

  return (
    <div className="flex flex-col gap-6">
      <div className="border-b border-beige pb-4">
        <h1 className="font-display text-3xl font-medium text-charcoal">
          Inventory Control
        </h1>
        <p className="mt-1 text-sm text-muted-brown">
          Inspect live stock counts and update variant quantities cleanly.
        </p>
      </div>

      <AdminInventoryClient rows={rows} />
    </div>
  );
}

export default function AdminInventoryPage() {
  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminInventoryLoader />
    </React.Suspense>
  );
}
