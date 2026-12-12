"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Mail,
  RefreshCw,
  ShoppingBag,
  XCircle,
} from "lucide-react";
import { Badge, Button } from "@/components/ui";
import { COD_CONFIG } from "@/lib/config/commerce";
import { formatINR } from "@/lib/format";
import type { OrderRecord, PaymentAttemptRecord } from "@/types";
import { CheckoutProgress } from "./CheckoutProgress";

export interface OrderConfirmationClientProps {
  initialOrder: OrderRecord;
}

export function OrderConfirmationClient({
  initialOrder,
}: OrderConfirmationClientProps) {
  const [order, setOrder] = React.useState<OrderRecord>(initialOrder);
  const [isRefreshing, setIsRefreshing] = React.useState(false);

  const awaitingWebhook =
    order.paymentMethod === "razorpay" && order.paymentStatus === "authorized";

  const refreshOrderStatus = React.useCallback(async () => {
    setIsRefreshing(true);
    try {
      const res = await fetch(`/api/orders/${order.id}/status`, {
        cache: "no-store",
      });
      if (!res.ok) return;
      const json = (await res.json()) as {
        order?: {
          status: OrderRecord["status"];
          paymentStatus: OrderRecord["paymentStatus"];
          stockDecremented: boolean;
        };
        payments?: {
          id: string;
          provider: string;
          provider_order_id: string | null;
          provider_payment_id: string | null;
          amount: number | string;
          currency: string;
          status: PaymentAttemptRecord["status"];
          method: string | null;
          created_at: string;
        }[];
      };

      if (json.order) {
        const nextOrder = json.order;
        setOrder((prev) => ({
          ...prev,
          status: nextOrder.status,
          paymentStatus: nextOrder.paymentStatus,
          stockDecremented: nextOrder.stockDecremented,
          payments: json.payments
            ? json.payments.map((p) => ({
                id: p.id,
                provider: p.provider,
                providerOrderId: p.provider_order_id,
                providerPaymentId: p.provider_payment_id,
                amount: Number(p.amount),
                currency: p.currency,
                status: p.status,
                method: p.method,
                createdAt: p.created_at,
              }))
            : prev.payments,
        }));
      }
    } finally {
      setIsRefreshing(false);
    }
  }, [order.id]);

  // Poll cleanly only while waiting for Razorpay webhook confirmation
  React.useEffect(() => {
    if (!awaitingWebhook) return;
    let cancelled = false;
    let ticks = 0;

    const timer = setInterval(() => {
      ticks += 1;
      if (ticks > 10 || cancelled) {
        clearInterval(timer);
        return;
      }
      void fetch(`/api/orders/${order.id}/status`, { cache: "no-store" })
        .then((res) => (res.ok ? res.json() : null))
        .then((json: {
          order?: {
            status: OrderRecord["status"];
            paymentStatus: OrderRecord["paymentStatus"];
            stockDecremented: boolean;
          };
          payments?: {
            id: string;
            provider: string;
            provider_order_id: string | null;
            provider_payment_id: string | null;
            amount: number | string;
            currency: string;
            status: PaymentAttemptRecord["status"];
            method: string | null;
            created_at: string;
          }[];
        } | null) => {
          if (cancelled || !json?.order) return;
          const nextOrder = json.order;
          setOrder((prev) => ({
            ...prev,
            status: nextOrder.status,
            paymentStatus: nextOrder.paymentStatus,
            stockDecremented: nextOrder.stockDecremented,
            payments: json.payments
              ? json.payments.map((p) => ({
                  id: p.id,
                  provider: p.provider,
                  providerOrderId: p.provider_order_id,
                  providerPaymentId: p.provider_payment_id,
                  amount: Number(p.amount),
                  currency: p.currency,
                  status: p.status,
                  method: p.method,
                  createdAt: p.created_at,
                }))
              : prev.payments,
          }));
        })
        .catch(() => {
          // Ignore transient poll failure
        });
    }, 3000);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [awaitingWebhook, order.id]);

  const paymentBadgeLabel =
    order.paymentMethod === "cod"
      ? COD_CONFIG.displayPaymentStatus
      : order.paymentStatus === "captured"
        ? "Paid · Webhook Verified"
        : order.paymentStatus === "authorized"
          ? "Signature Verified · Awaiting Webhook"
          : order.paymentStatus === "failed"
            ? "Payment Failed"
            : order.paymentStatus === "refunded"
              ? "Refunded"
              : "Payment Pending";

  const paymentBadgeVariant =
    order.paymentStatus === "captured"
      ? "success"
      : order.paymentStatus === "failed"
        ? "error"
        : order.paymentStatus === "refunded" || order.paymentMethod === "cod"
          ? "demo"
          : "warning";

  return (
    <div className="mt-6 flex flex-col gap-8">
      <CheckoutProgress activeStep={6} maxReachedStep={6} />

      {/* Authoritative Status Card */}
      <div className="rounded-card border border-beige bg-pure-white p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3.5">
            {order.paymentStatus === "failed" ? (
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-error-bg text-error">
                <XCircle className="h-6 w-6" aria-hidden="true" />
              </div>
            ) : awaitingWebhook || order.paymentStatus === "pending" && order.paymentMethod === "razorpay" ? (
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-warning-bg text-warning">
                <Clock className="h-6 w-6" aria-hidden="true" />
              </div>
            ) : (
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-success-bg text-success">
                <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
              </div>
            )}

            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
                Order Reference · {order.orderNumber}
              </p>
              <h1 className="mt-1 font-display text-3xl font-medium text-charcoal sm:text-4xl">
                {order.paymentMethod === "cod"
                  ? "Cash on Delivery Order Placed"
                  : order.paymentStatus === "captured"
                    ? "Order Confirmed & Paid"
                    : awaitingWebhook
                      ? "Payment Signature Verified"
                      : order.paymentStatus === "failed"
                        ? "Payment Not Completed"
                        : order.paymentStatus === "refunded"
                          ? "Order Refunded"
                          : "Order Created — Awaiting Payment"}
              </h1>
              <p className="mt-1.5 max-w-2xl text-sm text-muted-brown">
                {order.paymentMethod === "cod"
                  ? `Order status is “${order.status}” with payment status “${COD_CONFIG.displayPaymentStatus}”. Inventory has been reserved atomically.`
                  : order.paymentStatus === "captured"
                    ? "Your Razorpay test payment was verified via webhook signature and inventory was decremented atomically."
                    : awaitingWebhook
                      ? "The checkout HMAC signature verified cleanly, and we are waiting for Razorpay's `payment.captured` webhook (the source of truth) to finalize payment and decrement stock."
                      : order.paymentStatus === "failed"
                        ? "This payment attempt failed or expired. Reserved stock remains available."
                        : "Waiting for Razorpay payment completion and webhook verification."}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={paymentBadgeVariant}>{paymentBadgeLabel}</Badge>
            <Badge variant="outline">
              Order: {order.status.replace("_", " ")}
            </Badge>
          </div>
        </div>

        {(awaitingWebhook ||
          (order.paymentMethod === "razorpay" &&
            order.paymentStatus === "pending")) && (
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-editorial border border-warning/40 bg-warning-bg/70 px-4 py-3 text-xs text-warning">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Note: Frontend callback never marks an order paid on its own.
                Make sure your Razorpay test webhook (`POST /api/webhooks/razorpay`)
                is reachable (via tunnel locally — see{" "}
                <code>docs/RAZORPAY_SETUP.md</code>).
              </span>
            </div>
            <Button
              variant="secondary"
              size="sm"
              isLoading={isRefreshing}
              onClick={() => void refreshOrderStatus()}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              Refresh Status
            </Button>
          </div>
        )}

        <div className="mt-5 flex items-center gap-2 rounded-editorial border border-beige bg-warm-white px-4 py-3 text-xs text-muted-brown">
          <Mail className="h-4 w-4 shrink-0 text-charcoal" aria-hidden="true" />
          <span>
            Order confirmation email hook executed on the server (placeholder
            mode until an email provider key is configured).
          </span>
        </div>
      </div>

      {/* Details Grid */}
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        <div className="flex flex-col gap-6 lg:col-span-8">
          {/* Items */}
          <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
            <h2 className="font-display text-2xl font-medium text-charcoal">
              Items Ordered ({order.items.length})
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
                  <div className="text-right">
                    <p className="text-sm font-semibold text-charcoal tabular-nums">
                      {formatINR(item.lineTotal)}
                    </p>
                    <p className="text-[11px] text-muted-brown tabular-nums">
                      {formatINR(item.unitPrice)} each
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          {/* Payment Attempts */}
          <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
            <h2 className="font-display text-2xl font-medium text-charcoal">
              Payment Attempts
            </h2>
            {order.payments.length === 0 ? (
              <p className="mt-3 text-xs text-muted-brown">
                No payment attempts recorded yet.
              </p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-beige text-[11px] uppercase tracking-[0.08em] text-muted-brown">
                    <tr>
                      <th className="py-2 pr-3">Provider</th>
                      <th className="py-2 pr-3">Method</th>
                      <th className="py-2 pr-3">Ref / Payment ID</th>
                      <th className="py-2 pr-3">Amount</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-beige/70">
                    {order.payments.map((attempt) => (
                      <tr key={attempt.id}>
                        <td className="py-2.5 pr-3 font-medium capitalize text-charcoal">
                          {attempt.provider}
                        </td>
                        <td className="py-2.5 pr-3 uppercase text-muted-brown">
                          {attempt.method || "—"}
                        </td>
                        <td className="py-2.5 pr-3 font-mono text-[11px] text-muted-brown">
                          {attempt.providerPaymentId ||
                            attempt.providerOrderId ||
                            "—"}
                        </td>
                        <td className="py-2.5 pr-3 font-medium text-charcoal tabular-nums">
                          {formatINR(attempt.amount)}
                        </td>
                        <td className="py-2.5">
                          <Badge
                            variant={
                              attempt.status === "captured"
                                ? "success"
                                : attempt.status === "failed"
                                  ? "error"
                                  : attempt.status === "authorized"
                                    ? "warning"
                                    : "demo"
                            }
                            size="sm"
                          >
                            {attempt.provider === "cod" &&
                            attempt.status === "pending"
                              ? COD_CONFIG.displayPaymentStatus
                              : attempt.status}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Right Summary */}
        <aside className="flex flex-col gap-6 lg:col-span-4">
          <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
            <h2 className="font-display text-2xl font-medium text-charcoal">
              Totals & GST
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
                  <span>GST Included</span>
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
              Delivery Address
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
            {order.customerGstin && (
              <p className="mt-1 font-mono text-[11px] text-muted-brown">
                Customer GSTIN: {order.customerGstin}
              </p>
            )}
          </div>

          <div className="flex flex-col gap-2.5">
            <Link
              href={`/orders/${order.id}/tracking`}
              className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-editorial bg-charcoal px-5 text-xs font-medium uppercase tracking-[0.12em] text-warm-white transition-colors hover:bg-charcoal/90"
            >
              Track Delivery Timeline
            </Link>
            <Link
              href={`/orders/${order.id}`}
              className="inline-flex h-11 w-full items-center justify-center rounded-editorial border border-beige bg-pure-white px-5 text-xs font-medium uppercase tracking-[0.12em] text-charcoal transition-colors hover:border-charcoal"
            >
              View Order Details
            </Link>
            <Link
              href="/shop"
              className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-editorial border border-beige bg-transparent px-5 text-xs font-medium uppercase tracking-[0.12em] text-charcoal transition-colors hover:bg-beige/40"
            >
              <ShoppingBag className="h-4 w-4" aria-hidden="true" />
              Continue Shopping
            </Link>
          </div>
        </aside>
      </div>
    </div>
  );
}
