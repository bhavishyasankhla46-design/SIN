import type { Metadata } from "next";
import { CheckoutClient } from "@/components/checkout";
import { Breadcrumbs } from "@/components/ui";

export const metadata: Metadata = {
  title: "Checkout",
  description:
    "Complete your VELZORA order with Indian address validation, server-verified totals, and Razorpay Test Mode or Cash on Delivery.",
};

export default function CheckoutPage() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Shopping Bag", href: "/cart" },
          { label: "Checkout" },
        ]}
      />

      <div className="mt-4 border-b border-beige pb-6">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
          Secure Checkout · INR (₹)
        </p>
        <h1 className="mt-1 font-display text-4xl font-medium tracking-tight text-charcoal sm:text-5xl">
          Checkout
        </h1>
      </div>

      <CheckoutClient />
    </div>
  );
}
