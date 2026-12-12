import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { AlertTriangle, ArrowRight, Boxes, IndianRupee, Package, ShoppingBag } from "lucide-react";
import { Badge, Skeleton } from "@/components/ui";
import { formatINR } from "@/lib/format";
import { formatOrderStatusLabel } from "@/lib/orders/lifecycle";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import type { OrderStatus } from "@/types";

export const metadata: Metadata = {
  title: "Admin Overview",
};

async function AdminDashboardLoader() {
  const admin = await guardAdminPage();
  if (!admin) return null;

  const supabaseAdmin = createSupabaseAdminClient();

  const [
    { data: orders },
    { count: activeProductsCount },
    { data: lowStockRows },
    { count: openReturnsCount },
    { data: recentOrders },
  ] = await Promise.all([
    supabaseAdmin
      .from("orders")
      .select("id, status, payment_status, payment_method, total_amount, cancel_status"),
    supabaseAdmin
      .from("products")
      .select("id", { count: "exact", head: true })
      .eq("is_active", true),
    supabaseAdmin
      .from("inventory")
      .select(
        "variant_id, quantity, low_stock_threshold, product_variants ( sku, size, color, products ( name ) )"
      )
      .lte("quantity", 5)
      .order("quantity", { ascending: true })
      .limit(10),
    supabaseAdmin
      .from("returns")
      .select("id", { count: "exact", head: true })
      .eq("status", "requested"),
    supabaseAdmin
      .from("orders")
      .select("id, order_number, customer_name, status, payment_status, payment_method, total_amount, created_at")
      .order("created_at", { ascending: false })
      .limit(8),
  ]);

  const allOrders = orders ?? [];
  const paidRevenue = allOrders
    .filter((o) => o.payment_status === "captured")
    .reduce((sum, o) => sum + Number(o.total_amount), 0);
  const codPendingAmount = allOrders
    .filter(
      (o) =>
        o.payment_method === "cod" &&
        o.payment_status === "pending" &&
        o.status !== "cancelled" &&
        o.status !== "refunded"
    )
    .reduce((sum, o) => sum + Number(o.total_amount), 0);
  const pendingCancelCount = allOrders.filter(
    (o) => o.cancel_status === "requested"
  ).length;

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="font-display text-3xl font-medium text-charcoal sm:text-4xl">
          Admin Dashboard
        </h1>
        <p className="mt-1 text-sm text-muted-brown">
          Live store metrics queried from Postgres via verified administrator
          role checks.
        </p>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-card border border-beige bg-pure-white p-5">
          <div className="flex items-center justify-between text-xs uppercase tracking-[0.1em] text-muted-brown">
            <span>Total Orders</span>
            <Package className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mt-2 font-display text-3xl font-medium text-charcoal tabular-nums">
            {allOrders.length}
          </p>
          <p className="mt-1 text-xs text-muted-brown">
            {pendingCancelCount + (openReturnsCount ?? 0)} pending cancel/return
            requests
          </p>
        </div>

        <div className="rounded-card border border-beige bg-pure-white p-5">
          <div className="flex items-center justify-between text-xs uppercase tracking-[0.1em] text-muted-brown">
            <span>Captured Revenue</span>
            <IndianRupee className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mt-2 font-display text-3xl font-medium text-charcoal tabular-nums">
            {formatINR(paidRevenue)}
          </p>
          <p className="mt-1 text-xs text-muted-brown">
            COD unpaid: {formatINR(codPendingAmount)}
          </p>
        </div>

        <div className="rounded-card border border-beige bg-pure-white p-5">
          <div className="flex items-center justify-between text-xs uppercase tracking-[0.1em] text-muted-brown">
            <span>Active Products</span>
            <ShoppingBag className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mt-2 font-display text-3xl font-medium text-charcoal tabular-nums">
            {activeProductsCount ?? 0}
          </p>
          <Link
            href="/admin/products"
            className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-charcoal underline underline-offset-4"
          >
            Manage catalogue
          </Link>
        </div>

        <div className="rounded-card border border-beige bg-pure-white p-5">
          <div className="flex items-center justify-between text-xs uppercase tracking-[0.1em] text-muted-brown">
            <span>Low Stock Alerts</span>
            <Boxes className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mt-2 font-display text-3xl font-medium text-charcoal tabular-nums">
            {(lowStockRows ?? []).length}
          </p>
          <Link
            href="/admin/inventory"
            className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-charcoal underline underline-offset-4"
          >
            Update stock levels
          </Link>
        </div>
      </div>

      {/* Low Stock Watchlist */}
      <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-warning" aria-hidden="true" />
            <h2 className="font-display text-2xl font-medium text-charcoal">
              Low Stock Variants (&le; 5 units)
            </h2>
          </div>
          <Link
            href="/admin/inventory"
            className="inline-flex items-center gap-1 text-xs font-medium uppercase tracking-[0.1em] text-charcoal underline underline-offset-4"
          >
            All Inventory
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {!lowStockRows || lowStockRows.length === 0 ? (
          <p className="mt-3 text-sm text-muted-brown">
            All variants currently exceed the 5-unit low stock threshold.
          </p>
        ) : (
          <ul className="mt-4 divide-y divide-beige">
            {lowStockRows.map((row) => {
              const variant = Array.isArray(row.product_variants)
                ? row.product_variants[0]
                : row.product_variants;
              const product = variant?.products
                ? Array.isArray(variant.products)
                  ? variant.products[0]
                  : variant.products
                : null;
              return (
                <li
                  key={row.variant_id}
                  className="flex flex-wrap items-center justify-between gap-3 py-2.5 text-xs"
                >
                  <div>
                    <span className="font-medium text-charcoal">
                      {product?.name ?? "Product"}
                    </span>{" "}
                    <span className="text-muted-brown">
                      ({variant?.size} · {variant?.color} · SKU {variant?.sku})
                    </span>
                  </div>
                  <Badge
                    variant={row.quantity === 0 ? "error" : "warning"}
                    size="sm"
                  >
                    {row.quantity} left
                  </Badge>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Recent Orders */}
      <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            Recent Orders
          </h2>
          <Link
            href="/admin/orders"
            className="inline-flex items-center gap-1 text-xs font-medium uppercase tracking-[0.1em] text-charcoal underline underline-offset-4"
          >
            Manage All Orders
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {!recentOrders || recentOrders.length === 0 ? (
          <p className="mt-3 text-sm text-muted-brown">No orders placed yet.</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-beige text-[11px] uppercase tracking-[0.08em] text-muted-brown">
                <tr>
                  <th className="py-2 pr-3">Order</th>
                  <th className="py-2 pr-3">Customer</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Payment</th>
                  <th className="py-2 pr-3">Total</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-beige/70">
                {recentOrders.map((order) => (
                  <tr key={order.id}>
                    <td className="py-2.5 pr-3 font-mono font-medium text-charcoal">
                      {order.order_number}
                    </td>
                    <td className="py-2.5 pr-3 text-charcoal">
                      {order.customer_name || "Customer"}
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge variant="outline" size="sm">
                        {formatOrderStatusLabel(order.status as OrderStatus)}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3 text-muted-brown">
                      {order.payment_method === "cod" &&
                      order.payment_status === "pending"
                        ? "COD - unpaid"
                        : order.payment_status}
                    </td>
                    <td className="py-2.5 pr-3 font-semibold text-charcoal tabular-nums">
                      {formatINR(Number(order.total_amount))}
                    </td>
                    <td className="py-2.5">
                      <Link
                        href={`/admin/orders/${order.id}`}
                        className="font-medium text-charcoal underline underline-offset-4"
                      >
                        Inspect
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default function AdminDashboardPage() {
  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminDashboardLoader />
    </React.Suspense>
  );
}
