import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { OrderStatusTimeline } from "@/components/orders";
import { CatalogUnavailableState } from "@/components/product";
import { Badge, Breadcrumbs, Skeleton } from "@/components/ui";
import { formatOrderStatusLabel } from "@/lib/orders/lifecycle";
import { fetchCustomerOrderRecord } from "@/lib/orders/queries";
import {
  getMissingSupabasePublicVars,
  isSupabaseConfigured,
} from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export const metadata: Metadata = {
  title: "Track Order",
  description: "Live milestone timeline and delivery tracking updates.",
};

export function generateStaticParams() {
  return [{ id: "__placeholder__" }];
}

async function OrderTrackingLoader({ orderId }: { orderId: string }) {
  if (orderId === "__placeholder__") return null;

  if (!isSupabaseConfigured()) {
    return (
      <CatalogUnavailableState
        title="Tracking Requires Supabase"
        message="Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local to view live order tracking."
        missingVars={getMissingSupabasePublicVars()}
      />
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect(
      `/auth/login?next=${encodeURIComponent(`/orders/${orderId}/tracking`)}`
    );
  }

  const order = await fetchCustomerOrderRecord(orderId, user.id);
  if (!order) notFound();

  return (
    <div className="mt-6 flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-card border border-beige bg-pure-white p-6">
        <div>
          <p className="font-mono text-xs font-semibold uppercase tracking-[0.12em] text-muted-brown">
            {order.orderNumber}
          </p>
          <h1 className="mt-1 font-display text-3xl font-medium text-charcoal sm:text-4xl">
            Order Tracking
          </h1>
          <p className="mt-1 text-xs text-muted-brown">
            Shipping method: {order.shippingMethod} · Destination:{" "}
            {order.shippingAddress.city}, {order.shippingAddress.state}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Badge variant="outline">{formatOrderStatusLabel(order.status)}</Badge>
          <Link
            href={`/orders/${order.id}`}
            className="inline-flex h-10 items-center gap-1.5 rounded-editorial border border-beige px-4 text-xs font-medium uppercase tracking-[0.1em] text-charcoal hover:border-charcoal"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Order Details
          </Link>
        </div>
      </div>

      <div className="rounded-card border border-beige bg-pure-white p-6">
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

export default async function CustomerOrderTrackingPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Orders", href: "/orders" },
          { label: "Tracking" },
        ]}
      />

      <React.Suspense
        fallback={
          <div className="mt-8 flex flex-col gap-4">
            <Skeleton className="h-28 w-full" rounded="card" />
            <Skeleton className="h-72 w-full" rounded="card" />
          </div>
        }
      >
        <OrderTrackingLoader orderId={id} />
      </React.Suspense>
    </main>
  );
}
