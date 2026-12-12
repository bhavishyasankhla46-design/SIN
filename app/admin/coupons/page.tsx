import * as React from "react";
import type { Metadata } from "next";
import {
  AdminCouponsClient,
  type AdminCouponRow,
} from "@/components/admin/AdminCouponsClient";
import { Skeleton } from "@/components/ui";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";

export const metadata: Metadata = {
  title: "Admin Coupons",
};

async function AdminCouponsLoader() {
  const admin = await guardAdminPage();
  if (!admin) return null;

  const supabaseAdmin = createSupabaseAdminClient();

  const { data: rows } = await supabaseAdmin
    .from("coupons")
    .select("*")
    .order("created_at", { ascending: false });

  const coupons: AdminCouponRow[] = (rows ?? []).map((row) => ({
    id: row.id,
    code: row.code,
    description: row.description ?? "",
    discountType: row.discount_type,
    discountValue: Number(row.discount_value),
    minOrderAmount: Number(row.min_order_amount),
    maxDiscountAmount:
      row.max_discount_amount !== null
        ? Number(row.max_discount_amount)
        : null,
    usageLimit: row.usage_limit,
    usedCount: row.used_count,
    startsAt: row.starts_at ?? "",
    expiresAt: row.expires_at ?? "",
    isActive: Boolean(row.is_active),
  }));

  return (
    <div className="flex flex-col gap-6">
      <div className="border-b border-beige pb-4">
        <h1 className="font-display text-3xl font-medium text-charcoal">
          Promo Coupons
        </h1>
        <p className="mt-1 text-sm text-muted-brown">
          Create, edit, or disable percentage and flat INR discount codes.
        </p>
      </div>

      <AdminCouponsClient coupons={coupons} />
    </div>
  );
}

export default function AdminCouponsPage() {
  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminCouponsLoader />
    </React.Suspense>
  );
}
