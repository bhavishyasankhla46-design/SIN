import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { ArrowRight, Package, Truck } from "lucide-react";
import { CatalogUnavailableState } from "@/components/product";
import { Badge, Breadcrumbs, Skeleton } from "@/components/ui";
import { COD_CONFIG } from "@/lib/config/commerce";
import { formatINR } from "@/lib/format";
import { formatOrderStatusLabel } from "@/lib/orders/lifecycle";
import {
  getMissingSupabasePublicVars,
  isSupabaseConfigured,
} from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import type { OrderStatus } from "@/types";

export const metadata: Metadata = {
  title: "My Orders",
  description: "View order history, payment status, tracking timelines, and returns.",
};

async function OrdersListLoader() {
  if (!isSupabaseConfigured()) {
    return (
      <CatalogUnavailableState
        title="Orders Require Supabase"
        message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local to view customer orders."
        missingVars={getMissingSupabasePublicVars()}
      />
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/auth/login?next=/orders");
  }

  const { data: orders, error } = await supabase
    .from("orders")
    .select(
      "id, order_number, status, payment_status, payment_method, total_amount, cancel_status, created_at, order_items ( id, product_name, quantity )"
    )
    .eq("user_id", user.id)
    .order("created_at", { ascending: false });

  if (error) {
    return (
      <div className="my-8 rounded-card border border-error/40 bg-error-bg/40 p-6 text-sm text-error">
        Unable to load your orders: {error.message}
      </div>
    );
  }

  if (!orders || orders.length === 0) {
    return (
      <div className="my-12 flex flex-col items-center justify-center gap-4 rounded-card border border-beige bg-pure-white px-6 py-16 text-center">
        <div className="flex h-14 w-14 items-center justify-center rounded-full border border-beige bg-warm-white text-muted-brown">
          <Package className="h-6 w-6" aria-hidden="true" />
        </div>
        <h2 className="font-display text-2xl font-medium text-charcoal">
          No orders placed yet
        </h2>
        <p className="max-w-md text-sm text-muted-brown">
          Once you complete checkout, your order status, live delivery tracking,
          and GST receipts appear here.
        </p>
        <Link
          href="/shop"
          className="mt-2 inline-flex h-11 items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.12em] text-warm-white transition-colors hover:bg-charcoal/90"
        >
          Explore Shop All
        </Link>
      </div>
    );
  }

  return (
    <ul className="mt-8 flex flex-col gap-4">
      {orders.map((order) => {
        const items = (order.order_items ?? []) as {
          id: string;
          product_name: string;
          quantity: number;
        }[];
        const totalUnits = items.reduce((s, it) => s + it.quantity, 0);
        const status = order.status as OrderStatus;
        const paymentBadge =
          order.payment_method === "cod" && order.payment_status === "pending"
            ? COD_CONFIG.displayPaymentStatus
            : order.payment_status === "captured"
              ? "Paid"
              : order.payment_status;

        return (
          <li
            key={order.id}
            className="flex flex-col justify-between gap-4 rounded-card border border-beige bg-pure-white p-5 sm:flex-row sm:items-center sm:p-6"
          >
            <div className="flex flex-col gap-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-sm font-semibold text-charcoal">
                  {order.order_number}
                </span>
                <Badge
                  variant={
                    status === "delivered"
                      ? "success"
                      : status === "cancelled"
                        ? "error"
                        : status === "returned" || status === "refunded"
                          ? "demo"
                          : "warning"
                  }
                  size="sm"
                >
                  {formatOrderStatusLabel(status)}
                </Badge>
                <Badge variant="outline" size="sm">
                  Payment: {paymentBadge}
                </Badge>
                {order.cancel_status === "requested" && (
                  <Badge variant="warning" size="sm">
                    Cancel Requested
                  </Badge>
                )}
              </div>

              <p className="text-xs text-muted-brown">
                Placed on{" "}
                {new Date(order.created_at).toLocaleDateString("en-IN", {
                  dateStyle: "medium",
                })}{" "}
                · {totalUnits} {totalUnits === 1 ? "item" : "items"} ·{" "}
                <strong className="text-charcoal">
                  {formatINR(Number(order.total_amount))}
                </strong>
              </p>

              {items.length > 0 && (
                <p className="truncate text-xs text-charcoal/85">
                  {items.map((it) => `${it.product_name} ×${it.quantity}`).join(", ")}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5 shrink-0">
              <Link
                href={`/orders/${order.id}/tracking`}
                className="inline-flex h-10 items-center gap-1.5 rounded-editorial border border-beige bg-transparent px-4 text-xs font-medium uppercase tracking-[0.1em] text-charcoal hover:border-charcoal"
              >
                <Truck className="h-3.5 w-3.5" aria-hidden="true" />
                Track
              </Link>
              <Link
                href={`/orders/${order.id}`}
                className="inline-flex h-10 items-center gap-1.5 rounded-editorial bg-charcoal px-4 text-xs font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90"
              >
                Order Details
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export default function CustomerOrdersPage() {
  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12 lg:px-8">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "My Account", href: "/account" },
          { label: "Orders" },
        ]}
      />

      <div className="mt-4 flex flex-wrap items-end justify-between gap-4 border-b border-beige pb-6">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
            Order Management
          </p>
          <h1 className="mt-1 font-display text-4xl font-medium tracking-tight text-charcoal sm:text-5xl">
            My Orders
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-brown">
            Track deliveries, inspect GST summaries, request eligible
            cancellations or returns, and check refund status.
          </p>
        </div>

        <Link
          href="/account"
          className="inline-flex h-10 items-center justify-center rounded-editorial border border-beige bg-pure-white px-4 text-xs font-medium uppercase tracking-[0.1em] text-charcoal hover:border-charcoal"
        >
          Account Settings
        </Link>
      </div>

      <React.Suspense
        fallback={
          <div className="mt-8 flex flex-col gap-4">
            <Skeleton className="h-28 w-full" rounded="card" />
            <Skeleton className="h-28 w-full" rounded="card" />
          </div>
        }
      >
        <OrdersListLoader />
      </React.Suspense>
    </main>
  );
}
