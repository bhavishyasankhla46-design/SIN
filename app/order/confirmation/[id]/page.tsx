import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { OrderConfirmationClient } from "@/components/checkout";
import { CatalogUnavailableState } from "@/components/product";
import { Breadcrumbs, Skeleton } from "@/components/ui";
import {
  getMissingSupabasePublicVars,
  isSupabaseConfigured,
} from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import type { OrderItemRecord, OrderRecord, PaymentAttemptRecord } from "@/types";

export const metadata: Metadata = {
  title: "Order Confirmation",
  description: "Verified order summary and real-time Razorpay / COD payment status.",
};

export function generateStaticParams() {
  return [{ id: "__placeholder__" }];
}

async function OrderConfirmationLoader({ orderId }: { orderId: string }) {
  if (orderId === "__placeholder__") {
    return null;
  }

  if (!isSupabaseConfigured()) {
    return (
      <CatalogUnavailableState
        title="Order Verification Requires Supabase"
        message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local to view verified order records."
        missingVars={getMissingSupabasePublicVars()}
      />
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect(`/auth/login?next=${encodeURIComponent(`/order/confirmation/${orderId}`)}`);
  }

  const { data: orderRow, error } = await supabase
    .from("orders")
    .select("*")
    .eq("id", orderId)
    .eq("user_id", user.id)
    .maybeSingle();

  if (error || !orderRow) {
    notFound();
  }

  const [{ data: itemRows }, { data: paymentRows }] = await Promise.all([
    supabase
      .from("order_items")
      .select("*")
      .eq("order_id", orderRow.id)
      .order("created_at", { ascending: true }),
    supabase
      .from("payments")
      .select("*")
      .eq("order_id", orderRow.id)
      .order("created_at", { ascending: false }),
  ]);

  const items: OrderItemRecord[] = (itemRows ?? []).map((row) => ({
    id: row.id,
    productId: row.product_id,
    variantId: row.variant_id,
    productName: row.product_name,
    brand: row.brand,
    sku: row.sku,
    size: row.size,
    color: row.color,
    hsnCode: row.hsn_code,
    taxRatePercent: Number(row.tax_rate_percent),
    taxAmount: Number(row.tax_amount),
    unitPrice: Number(row.unit_price),
    quantity: row.quantity,
    lineTotal: Number(row.line_total),
  }));

  const payments: PaymentAttemptRecord[] = (paymentRows ?? []).map((row) => ({
    id: row.id,
    provider: row.provider,
    providerOrderId: row.provider_order_id,
    providerPaymentId: row.provider_payment_id,
    amount: Number(row.amount),
    currency: row.currency,
    status: row.status,
    method: row.method,
    createdAt: row.created_at,
  }));

  const order: OrderRecord = {
    id: orderRow.id,
    orderNumber: orderRow.order_number,
    status: orderRow.status,
    paymentStatus: orderRow.payment_status,
    paymentMethod: orderRow.payment_method,
    shippingMethod: orderRow.shipping_method,
    customerName: orderRow.customer_name ?? "",
    customerEmail: orderRow.customer_email ?? user.email ?? "",
    customerPhone: orderRow.customer_phone ?? "",
    currency: "INR",
    subtotalAmount: Number(orderRow.subtotal_amount),
    discountAmount: Number(orderRow.discount_amount),
    shippingAmount: Number(orderRow.shipping_amount),
    taxRatePercent: Number(orderRow.tax_rate_percent),
    taxAmount: Number(orderRow.tax_amount),
    cgstAmount: Number(orderRow.cgst_amount),
    sgstAmount: Number(orderRow.sgst_amount),
    igstAmount: Number(orderRow.igst_amount),
    totalAmount: Number(orderRow.total_amount),
    customerGstin: orderRow.customer_gstin,
    couponCode: orderRow.coupon_code,
    stockDecremented: Boolean(orderRow.stock_decremented),
    shippingAddress: (orderRow.shipping_address ?? {}) as Record<
      string,
      string | undefined
    >,
    billingAddress: (orderRow.billing_address ?? {}) as Record<
      string,
      string | undefined
    >,
    notes: orderRow.notes,
    createdAt: orderRow.created_at,
    items,
    payments,
  };

  return <OrderConfirmationClient initialOrder={order} />;
}

export default async function OrderConfirmationPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Checkout", href: "/checkout" },
          { label: "Confirmation" },
        ]}
      />

      <React.Suspense
        fallback={
          <div className="mt-8 flex flex-col gap-6">
            <Skeleton className="h-14 w-full" rounded="card" />
            <Skeleton className="h-44 w-full" rounded="card" />
            <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
              <Skeleton className="h-64 lg:col-span-8" rounded="card" />
              <Skeleton className="h-64 lg:col-span-4" rounded="card" />
            </div>
          </div>
        }
      >
        <OrderConfirmationLoader orderId={id} />
      </React.Suspense>

      <div className="sr-only">
        <Link href="/shop">Shop All</Link>
      </div>
    </div>
  );
}
