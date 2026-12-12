import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { AdminOrderDetailClient } from "@/components/admin/AdminOrderDetailClient";
import { OrderStatusTimeline } from "@/components/orders";
import { Badge, Skeleton } from "@/components/ui";
import { COD_CONFIG } from "@/lib/config/commerce";
import { formatINR } from "@/lib/format";
import { formatOrderStatusLabel } from "@/lib/orders/lifecycle";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import type {
  CancelStatus,
  OrderHistoryEntry,
  OrderItemRecord,
  OrderRecord,
  OrderStatus,
  PaymentAttemptRecord,
  ReturnRequestRecord,
} from "@/types";

export const metadata: Metadata = {
  title: "Admin Order Details",
};

export function generateStaticParams() {
  return [{ id: "__placeholder__" }];
}

async function AdminOrderDetailLoader({ orderId }: { orderId: string }) {
  if (orderId === "__placeholder__") return null;

  const admin = await guardAdminPage();
  if (!admin) return null;

  const supabaseAdmin = createSupabaseAdminClient();

  const { data: orderRow, error } = await supabaseAdmin
    .from("orders")
    .select("*")
    .eq("id", orderId)
    .maybeSingle();

  if (error || !orderRow) notFound();

  const [
    { data: itemRows },
    { data: paymentRows },
    { data: historyRows },
    { data: returnRows },
  ] = await Promise.all([
    supabaseAdmin
      .from("order_items")
      .select("*")
      .eq("order_id", orderRow.id)
      .order("created_at", { ascending: true }),
    supabaseAdmin
      .from("payments")
      .select("*")
      .eq("order_id", orderRow.id)
      .order("created_at", { ascending: false }),
    supabaseAdmin
      .from("order_status_history")
      .select("*")
      .eq("order_id", orderRow.id)
      .order("created_at", { ascending: true }),
    supabaseAdmin
      .from("returns")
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

  const history: OrderHistoryEntry[] = (historyRows ?? []).map((row) => ({
    id: row.id,
    previousStatus: row.previous_status,
    newStatus: row.new_status,
    actorRole: row.actor_role,
    note: row.note,
    createdAt: row.created_at,
  }));

  const returns: ReturnRequestRecord[] = (returnRows ?? []).map((row) => ({
    id: row.id,
    orderId: row.order_id,
    reason: row.reason,
    status: row.status,
    refundAmount: row.refund_amount !== null ? Number(row.refund_amount) : null,
    adminNote: row.admin_note,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  }));

  const order: OrderRecord = {
    id: orderRow.id,
    orderNumber: orderRow.order_number,
    status: orderRow.status as OrderStatus,
    paymentStatus: orderRow.payment_status,
    paymentMethod: orderRow.payment_method,
    shippingMethod: orderRow.shipping_method,
    customerName: orderRow.customer_name ?? "",
    customerEmail: orderRow.customer_email ?? "",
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
    trackingNumber: orderRow.tracking_number,
    trackingCarrier: orderRow.tracking_carrier,
    deliveredAt: orderRow.delivered_at,
    cancelStatus: (orderRow.cancel_status ?? "none") as CancelStatus,
    cancelReason: orderRow.cancel_reason,
    cancelAdminNote: orderRow.cancel_admin_note,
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
    history,
    returns,
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            href="/admin/orders"
            className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.1em] text-muted-brown hover:text-charcoal"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            All Orders
          </Link>
          <h1 className="mt-1 font-display text-3xl font-medium text-charcoal">
            Order {order.orderNumber}
          </h1>
        </div>

        <div className="flex flex-wrap gap-2">
          <Badge variant="outline">{formatOrderStatusLabel(order.status)}</Badge>
          <Badge variant="demo">
            Payment:{" "}
            {order.paymentMethod === "cod" && order.paymentStatus === "pending"
              ? COD_CONFIG.displayPaymentStatus
              : order.paymentStatus}
          </Badge>
          <Badge variant={order.stockDecremented ? "success" : "outline"}>
            {order.stockDecremented ? "Stock Decremented" : "Stock Not Reserved"}
          </Badge>
        </div>
      </div>

      <AdminOrderDetailClient order={order} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-card border border-beige bg-pure-white p-5">
          <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-muted-brown">
            Customer & Address
          </h3>
          <p className="mt-2 text-sm font-medium text-charcoal">
            {order.customerName} ({order.customerEmail})
          </p>
          <p className="text-xs text-muted-brown">+91 {order.customerPhone}</p>
          <p className="mt-2 text-xs text-charcoal/85">
            {order.shippingAddress.line1}, {order.shippingAddress.city},{" "}
            {order.shippingAddress.state} — {order.shippingAddress.postalCode}
          </p>
        </div>

        <div className="rounded-card border border-beige bg-pure-white p-5">
          <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-muted-brown">
            Financial Summary
          </h3>
          <p className="mt-2 text-sm font-semibold text-charcoal tabular-nums">
            Total: {formatINR(order.totalAmount)}
          </p>
          <p className="mt-1 text-xs text-muted-brown tabular-nums">
            Subtotal {formatINR(order.subtotalAmount)} · Discount{" "}
            {formatINR(order.discountAmount)} · Shipping{" "}
            {formatINR(order.shippingAmount)}
          </p>
          <p className="mt-1 text-xs text-muted-brown tabular-nums">
            GST Included: {formatINR(order.taxAmount, { showDecimals: true })}
          </p>
        </div>
      </div>

      <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
        <h2 className="mb-4 font-display text-2xl font-medium text-charcoal">
          Status Audit Trail
        </h2>
        <OrderStatusTimeline
          currentStatus={order.status}
          history={order.history}
          trackingNumber={order.trackingNumber}
          trackingCarrier={order.trackingCarrier}
        />
      </div>
    </div>
  );
}

export default async function AdminOrderDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminOrderDetailLoader orderId={id} />
    </React.Suspense>
  );
}
