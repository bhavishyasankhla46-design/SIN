import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { Badge, Skeleton } from "@/components/ui";
import { formatINR } from "@/lib/format";
import { formatOrderStatusLabel } from "@/lib/orders/lifecycle";
import { guardAdminPage } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import type { OrderStatus } from "@/types";

export const metadata: Metadata = {
  title: "Admin Customers",
};

async function AdminCustomersLoader() {
  const admin = await guardAdminPage();
  if (!admin) return null;

  const supabaseAdmin = createSupabaseAdminClient();

  const [{ data: profiles }, { data: orders }] = await Promise.all([
    supabaseAdmin
      .from("profiles")
      .select("id, full_name, email, phone, role, created_at")
      .order("created_at", { ascending: false })
      .limit(100),
    supabaseAdmin
      .from("orders")
      .select("id, user_id, order_number, status, total_amount, created_at")
      .order("created_at", { ascending: false }),
  ]);

  const ordersByUser = new Map<
    string,
    { id: string; order_number: string; status: string; total_amount: number }[]
  >();
  for (const row of orders ?? []) {
    const list = ordersByUser.get(row.user_id) ?? [];
    list.push({
      id: row.id,
      order_number: row.order_number,
      status: row.status,
      total_amount: Number(row.total_amount),
    });
    ordersByUser.set(row.user_id, list);
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="border-b border-beige pb-4">
        <h1 className="font-display text-3xl font-medium text-charcoal">
          Customer Directory
        </h1>
        <p className="mt-1 text-sm text-muted-brown">
          Minimal customer profile view with order count and order links only.
        </p>
      </div>

      {!profiles || profiles.length === 0 ? (
        <div className="rounded-card border border-beige bg-pure-white p-10 text-center text-sm text-muted-brown">
          No registered customers found yet.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-card border border-beige bg-pure-white p-4">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-beige text-[11px] uppercase tracking-[0.08em] text-muted-brown">
              <tr>
                <th className="py-2.5 pr-3">Customer</th>
                <th className="py-2.5 pr-3">Contact</th>
                <th className="py-2.5 pr-3">Role</th>
                <th className="py-2.5 pr-3">Orders</th>
                <th className="py-2.5 pr-3">Total Value</th>
                <th className="py-2.5">Recent Orders</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-beige/70">
              {profiles.map((cust) => {
                const userOrders = ordersByUser.get(cust.id) ?? [];
                const totalValue = userOrders.reduce(
                  (sum, o) => sum + o.total_amount,
                  0
                );
                return (
                  <tr key={cust.id}>
                    <td className="py-3 pr-3">
                      <p className="font-medium text-charcoal">
                        {cust.full_name || "Unnamed User"}
                      </p>
                      <p className="text-[11px] text-muted-brown">
                        Joined{" "}
                        {new Date(cust.created_at).toLocaleDateString("en-IN")}
                      </p>
                    </td>
                    <td className="py-3 pr-3 text-muted-brown">
                      <p>{cust.email}</p>
                      {cust.phone && <p>+91 {cust.phone}</p>}
                    </td>
                    <td className="py-3 pr-3">
                      <Badge
                        variant={cust.role === "admin" ? "charcoal" : "outline"}
                        size="sm"
                      >
                        {cust.role}
                      </Badge>
                    </td>
                    <td className="py-3 pr-3 font-medium text-charcoal tabular-nums">
                      {userOrders.length}
                    </td>
                    <td className="py-3 pr-3 font-semibold text-charcoal tabular-nums">
                      {formatINR(totalValue)}
                    </td>
                    <td className="py-3">
                      {userOrders.length === 0 ? (
                        <span className="text-muted-brown">No orders</span>
                      ) : (
                        <div className="flex flex-wrap gap-1.5">
                          {userOrders.slice(0, 3).map((ord) => (
                            <Link
                              key={ord.id}
                              href={`/admin/orders/${ord.id}`}
                              className="rounded-subtle border border-beige px-2 py-0.5 font-mono text-[11px] text-charcoal hover:border-charcoal"
                            >
                              {ord.order_number} (
                              {formatOrderStatusLabel(ord.status as OrderStatus)})
                            </Link>
                          ))}
                        </div>
                      )}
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

export default function AdminCustomersPage() {
  return (
    <React.Suspense fallback={<Skeleton className="h-96 w-full" rounded="card" />}>
      <AdminCustomersLoader />
    </React.Suspense>
  );
}
