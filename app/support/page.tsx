import type { Metadata } from "next";
import Link from "next/link";
import { Breadcrumbs } from "@/components/ui";

export const metadata: Metadata = {
  title: "Customer Support",
  description:
    "Access Contact Us, Frequently Asked Questions, live order tracking, and store policies.",
};

export default function SupportPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8 lg:py-16">
      <Breadcrumbs
        items={[{ label: "Home", href: "/" }, { label: "Support" }]}
      />

      <div className="mt-8 rounded-card border border-beige bg-pure-white p-8 sm:p-10">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
          Customer Care · India
        </p>
        <h1 className="mt-2 font-display text-3xl font-medium text-charcoal sm:text-4xl">
          How Can We Help?
        </h1>
        <p className="mt-3 text-sm leading-relaxed text-muted-brown sm:text-base">
          For sizing guidance, order tracking once live checkout launches, or
          GST invoice inquiries, review our shipping & return guidelines below.
        </p>

        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          <Link
            href="/contact"
            className="rounded-editorial border border-beige bg-warm-white p-5 transition-colors hover:border-muted-brown"
          >
            <h2 className="font-display text-xl font-medium text-charcoal">
              Contact Us
            </h2>
            <p className="mt-1 text-xs text-muted-brown">
              Submit a direct inquiry with your order number to our support desk.
            </p>
          </Link>

          <Link
            href="/faq"
            className="rounded-editorial border border-beige bg-warm-white p-5 transition-colors hover:border-muted-brown"
          >
            <h2 className="font-display text-xl font-medium text-charcoal">
              FAQ Accordion
            </h2>
            <p className="mt-1 text-xs text-muted-brown">
              Answers covering INR shipping, Razorpay Test Mode, COD, and 7-day returns.
            </p>
          </Link>

          <Link
            href="/orders"
            className="rounded-editorial border border-beige bg-warm-white p-5 transition-colors hover:border-muted-brown"
          >
            <h2 className="font-display text-xl font-medium text-charcoal">
              Track &amp; Manage Orders
            </h2>
            <p className="mt-1 text-xs text-muted-brown">
              View live status timelines, request cancellations, or initiate returns.
            </p>
          </Link>

          <Link
            href="/return-refund-policy"
            className="rounded-editorial border border-beige bg-warm-white p-5 transition-colors hover:border-muted-brown"
          >
            <h2 className="font-display text-xl font-medium text-charcoal">
              Returns &amp; Refunds
            </h2>
            <p className="mt-1 text-xs text-muted-brown">
              7-day return eligibility and refund settlement guidelines (template).
            </p>
          </Link>
        </div>
      </div>
    </main>
  );
}
