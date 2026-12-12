import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Truck } from "lucide-react";
import {
  OrderActionsPanel,
  OrderStatusTimeline,
} from "@/components/orders";
import { CatalogUnavailableState } from "@/components/product";
import { Badge, Breadcrumbs, Skeleton } from "@/components/ui";
import { COD_CONFIG } from "@/lib/config/commerce";
import { formatINR } from "@/lib/format";
import { formatOrderStatusLabel } from "@/lib/orders/lifecycle";
import { fetchCustomerOrderRecord } from "@/lib/orders/queries";
import {
  getMissingSupabasePublicVars,
  isSupabaseConfigured,
} from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export const metadata: Metadata = {
  title: "Order Details",
  description:
    "View payment status, refund progress, GST invoice breakdown, and request cancellation or return.",
};

export function generateStaticParams() {
  return [{ id: "__placeholder__" }];
}

async function OrderDetailLoader({ orderId }: { orderId: string }) {
  if (orderId === "__placeholder__") return null;

  if (!isSupabaseConfigured()) {
    return (
      <CatalogUnavailableState
        title="Orders Require Supabase"
        message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local to view order details."
        missingVars={getMissingSupabasePublicVars()}
      />
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect(`/auth/login?next=${encodeURIComponent(`/orders/${orderId}`)}`);
  }

  const order = await fetchCustomerOrderRecord(orderId, user.id);
  if (!order) notFound();

  const paymentStatusDisplay =
    order.paymentMethod === "cod" && order.paymentStatus === "pending"
      ? COD_CONFIG.displayPaymentStatus
      : order.paymentStatus;

  const refundSummaryText =
    order.paymentStatus === "refunded"
      ? `Refund completed (${formatINR(order.totalAmount)}).`
      : order.returns?.some((r) => r.status === "requested" || r.status === "approved" || r.status === "picked_up")
        ? "Refund will be issued once your return pickup/review completes."
        : order.cancelStatus === "requested"
          ? "Refund pending cancellation approval."
          : order.paymentMethod === "cod"
            ? "No advance online payment collected (Cash on Delivery)."
            : "No refund initiated.";

  return (
    <div className="mt-6 flex flex-col gap-8">
      <div className="flex flex-wrap items-start justify-between gap-4 rounded-card border border-beige bg-pure-white p-6">
        <div>
          <p className="font-mono text-xs font-semibold uppercase tracking-[0.12em] text-muted-brown">
            {order.orderNumber}
          </p>
          <h1 className="mt-1 font-display text-3xl font-medium text-charcoal sm:text-4xl">
            Order Details
          </h1>
          <p className="mt-1 text-xs text-muted-brown">
            Placed on{" "}
            {new Date(order.createdAt).toLocaleString("en-IN", {
              dateStyle: "long",
              timeStyle: "short",
            })}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Badge variant="outline">{formatOrderStatusLabel(order.status)}</Badge>
          <Badge
            variant={
              order.paymentStatus === "captured"
                ? "success"
                : order.paymentStatus === "refunded"
                  ? "demo"
                  : order.paymentStatus === "failed"
                    ? "error"
                    : "warning"
            }
          >
            Payment: {paymentStatusDisplay}
          </Badge>
          <Link
            href={`/orders/${order.id}/tracking`}
            className="inline-flex h-9 items-center gap-1.5 rounded-editorial bg-charcoal px-4 text-xs font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90 print:hidden"
          >
            <Truck className="h-3.5 w-3.5" aria-hidden="true" />
            Track Delivery
          </Link>
        </div>
      </div>

      {/* Refund Status Banner */}
      <div className="rounded-card border border-beige bg-warm-white px-5 py-4 text-xs">
        <span className="font-semibold uppercase tracking-[0.1em] text-charcoal">
          Refund Status:{" "}
        </span>
        <span className="text-muted-brown">{refundSummaryText}</span>
      </div>

      <OrderActionsPanel order={order} />

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        <div className="flex flex-col gap-6 lg:col-span-8">
          <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
            <h2 className="font-display text-2xl font-medium text-charcoal">
              Items ({order.items.length})
            </h2>
            <ul className="mt-4 divide-y divide-beige">
              {order.items.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3.5 first:pt-0 last:pb-0"
                >
                  <div>
                    <p className="text-sm font-medium text-charcoal">
                      {item.productName}
                    </p>
                    <p className="text-xs text-muted-brown">
                      {item.brand} · {item.size} · {item.color} · SKU{" "}
                      {item.sku} · Qty {item.quantity}
                    </p>
                    <p className="mt-0.5 text-[11px] text-muted-brown">
                      HSN {item.hsnCode || "N/A"} · GST {item.taxRatePercent}% (
                      {formatINR(item.taxAmount, { showDecimals: true })})
                    </p>
                  </div>
                  <span className="text-sm font-semibold text-charcoal tabular-nums">
                    {formatINR(item.lineTotal)}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-display text-2xl font-medium text-charcoal">
                Tracking Timeline
              </h2>
              <Link
                href={`/orders/${order.id}/tracking`}
                className="text-xs font-medium uppercase tracking-[0.1em] text-charcoal underline underline-offset-4 print:hidden"
              >
                Full Tracking Page
              </Link>
            </div>
            <div className="mt-4">
              <OrderStatusTimeline
                currentStatus={order.status}
                history={order.history}
                trackingNumber={order.trackingNumber}
                trackingCarrier={order.trackingCarrier}
              />
            </div>
          </div>
        </div>

        <aside className="flex flex-col gap-6 lg:col-span-4">
          <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
            <h2 className="font-display text-2xl font-medium text-charcoal">
              Invoice & GST Summary
            </h2>
            <dl className="mt-4 flex flex-col gap-2.5 text-sm">
              <div className="flex justify-between">
                <dt className="text-muted-brown">Subtotal</dt>
                <dd className="font-medium text-charcoal tabular-nums">
                  {formatINR(order.subtotalAmount)}
                </dd>
              </div>
              {order.discountAmount > 0 && (
                <div className="flex justify-between text-success">
                  <dt>
                    Discount{" "}
                    {order.couponCode ? `(${order.couponCode})` : ""}
                  </dt>
                  <dd className="font-medium tabular-nums">
                    −{formatINR(order.discountAmount)}
                  </dd>
                </div>
              )}
              <div className="flex justify-between">
                <dt className="text-muted-brown">
                  Shipping ({order.shippingMethod})
                </dt>
                <dd className="font-medium text-charcoal tabular-nums">
                  {order.shippingAmount === 0
                    ? "Free"
                    : formatINR(order.shippingAmount)}
                </dd>
              </div>
              <div className="rounded-editorial border border-beige/70 bg-warm-white p-3 text-xs">
                <div className="flex justify-between font-medium text-charcoal">
                  <span>GST Component</span>
                  <span className="tabular-nums">
                    {formatINR(order.taxAmount, { showDecimals: true })}
                  </span>
                </div>
                {order.cgstAmount > 0 || order.sgstAmount > 0 ? (
                  <p className="mt-1 text-[11px] text-muted-brown">
                    CGST {formatINR(order.cgstAmount, { showDecimals: true })} +
                    SGST {formatINR(order.sgstAmount, { showDecimals: true })}
                  </p>
                ) : (
                  <p className="mt-1 text-[11px] text-muted-brown">
                    IGST {formatINR(order.igstAmount, { showDecimals: true })}
                  </p>
                )}
              </div>
              <div className="flex justify-between border-t border-beige pt-3 text-base font-semibold text-charcoal">
                <dt>Total</dt>
                <dd className="tabular-nums">{formatINR(order.totalAmount)}</dd>
              </div>
            </dl>
          </div>

          <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
            <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-muted-brown">
              Shipping Address
            </h3>
            <p className="mt-2 text-sm font-medium text-charcoal">
              {order.shippingAddress.fullName || order.customerName}
            </p>
            <p className="text-xs text-muted-brown">
              {order.shippingAddress.line1}
              {order.shippingAddress.line2
                ? `, ${order.shippingAddress.line2}`
                : ""}
            </p>
            <p className="text-xs text-muted-brown">
              {order.shippingAddress.city}, {order.shippingAddress.state} —{" "}
              {order.shippingAddress.postalCode}
            </p>
            <p className="mt-1 text-xs text-muted-brown">
              Mobile: +91 {order.shippingAddress.phone || order.customerPhone}
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}

export default async function CustomerOrderDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Orders", href: "/orders" },
          { label: "Order Details" },
        ]}
      />

      <React.Suspense
        fallback={
          <div className="mt-8 flex flex-col gap-6">
            <Skeleton className="h-32 w-full" rounded="card" />
            <Skeleton className="h-64 w-full" rounded="card" />
          </div>
        }
      >
        <OrderDetailLoader orderId={id} />
      </React.Suspense>
    </main>
  );
}
