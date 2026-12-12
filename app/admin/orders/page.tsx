import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { Badge, Skeleton } from "@/components/ui";
import { COD_CONFIG } from "@/lib/config/commerce";
import { formatINR } from "@/lib/format";
import {
  ALL_ORDER_STATUSES,
  formatOrderStatusLabel,
} from "@/lib/orders/lifecycle";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { cn } from "@/lib/utils";
import type { OrderStatus } from "@/types";

export const metadata: Metadata = {
  title: "Admin Orders",
};

async function AdminOrdersLoader({
  searchParams,
}: {
  searchParams: Promise<{ status?: string }>;
}) {
  const admin = await guardAdminPage();
  if (!admin) return null;

  const { status: rawFilter = "all" } = await searchParams;
  const supabaseAdmin = createSupabaseAdminClient();

  let query = supabaseAdmin
    .from("orders")
    .select(
      "id, order_number, customer_name, customer_email, status, payment_status, payment_method, cancel_status, total_amount, created_at, returns ( id, status )"
    )
    .order("created_at", { ascending: false })
    .limit(100);

  if (rawFilter === "requests") {
    query = query.eq("cancel_status", "requested");
  } else if (
    rawFilter !== "all" &&
    ALL_ORDER_STATUSES.some((s) => s.value === rawFilter)
  ) {
    query = query.eq("status", rawFilter);
  }

  const { data: orders, error } = await query;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-beige pb-4">
        <div>
          <h1 className="font-display text-3xl font-medium text-charcoal">
            Orders & Fulfillment
          </h1>
          <p className="mt-1 text-sm text-muted-brown">
            Filter orders, log status transitions, approve cancellations, and
            process return refunds.
          </p>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap gap-2">
        <Link
          href="/admin/orders"
          className={cn(
            "rounded-pill border px-3 py-1.5 text-xs font-medium",
            rawFilter === "all"
              ? "border-charcoal bg-charcoal text-warm-white"
              : "border-beige bg-pure-white text-charcoal hover:border-charcoal"
          )}
        >
          All Orders
        </Link>
        <Link
          href="/admin/orders?status=requests"
          className={cn(
            "rounded-pill border px-3 py-1.5 text-xs font-medium",
            rawFilter === "requests"
              ? "border-charcoal bg-charcoal text-warm-white"
              : "border-beige bg-pure-white text-charcoal hover:border-charcoal"
          )}
        >
          Cancel Requests
        </Link>
        {ALL_ORDER_STATUSES.map((st) => (
          <Link
            key={st.value}
            href={`/admin/orders?status=${st.value}`}
            className={cn(
              "rounded-pill border px-3 py-1.5 text-xs font-medium",
              rawFilter === st.value
                ? "border-charcoal bg-charcoal text-warm-white"
                : "border-beige bg-pure-white text-charcoal hover:border-charcoal"
            )}
          >
            {st.label}
          </Link>
        ))}
      </div>

      {error ? (
        <p className="rounded-card border border-error/40 bg-error-bg/40 p-4 text-sm text-error">
          Failed to query orders: {error.message}
        </p>
      ) : !orders || orders.length === 0 ? (
        <div className="rounded-card border border-beige bg-pure-white p-10 text-center text-sm text-muted-brown">
          No orders match filter “{rawFilter}”.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-card border border-beige bg-pure-white p-4">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-beige text-[11px] uppercase tracking-[0.08em] text-muted-brown">
              <tr>
                <th className="py-2.5 pr-3">Order #</th>
                <th className="py-2.5 pr-3">Customer</th>
                <th className="py-2.5 pr-3">Order Status</th>
                <th className="py-2.5 pr-3">Payment</th>
                <th className="py-2.5 pr-3">Requests</th>
                <th className="py-2.5 pr-3">Total</th>
                <th className="py-2.5">Manage</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-beige/70">
              {orders.map((order) => {
                const openReturns = (
                  (order.returns ?? []) as { id: string; status: string }[]
                ).filter((r) => r.status === "requested").length;

                return (
                  <tr key={order.id}>
                    <td className="py-3 pr-3 font-mono font-semibold text-charcoal">
                      {order.order_number}
                    </td>
                    <td className="py-3 pr-3">
                      <p className="font-medium text-charcoal">
                        {order.customer_name || "Customer"}
                      </p>
                      <p className="text-[11px] text-muted-brown">
                        {order.customer_email}
                      </p>
                    </td>
                    <td className="py-3 pr-3">
                      <Badge variant="outline" size="sm">
                        {formatOrderStatusLabel(order.status as OrderStatus)}
                      </Badge>
                    </td>
                    <td className="py-3 pr-3 text-muted-brown">
                      {order.payment_method === "cod" &&
                      order.payment_status === "pending"
                        ? COD_CONFIG.displayPaymentStatus
                        : order.payment_status}
                    </td>
                    <td className="py-3 pr-3">
                      <div className="flex flex-wrap gap-1">
                        {order.cancel_status === "requested" && (
                          <Badge variant="warning" size="sm">
                            Cancel Pending
                          </Badge>
                        )}
                        {openReturns > 0 && (
                          <Badge variant="warning" size="sm">
                            Return Open
                          </Badge>
                        )}
                        {order.cancel_status !== "requested" &&
                          openReturns === 0 && (
                            <span className="text-muted-brown">—</span>
                          )}
                      </div>
                    </td>
                    <td className="py-3 pr-3 font-semibold text-charcoal tabular-nums">
                      {formatINR(Number(order.total_amount))}
                    </td>
                    <td className="py-3">
                      <Link
                        href={`/admin/orders/${order.id}`}
                        className="font-medium text-charcoal underline underline-offset-4"
                      >
                        Open
                      </Link>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function AdminOrdersPage({
  searchParams,
}: {
  searchParams: Promise<{ status?: string }>;
}) {
  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminOrdersLoader searchParams={searchParams} />
    </React.Suspense>
  );
}
