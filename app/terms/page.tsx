import type { Metadata } from "next";
import Link from "next/link";
import { LegalTemplateNotice } from "@/components/legal/LegalTemplateNotice";
import { Breadcrumbs } from "@/components/ui";

export const metadata: Metadata = {
  title: "Terms and Conditions (Template)",
  description:
    "Template terms governing storefront preview, Demo listings, INR pricing, Razorpay Test Mode, and order fulfillment.",
};

export default function TermsPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Policies", href: "/policies" },
          { label: "Terms & Conditions" },
        ]}
      />

      <div className="mt-6 flex flex-col gap-8">
        <div className="border-b border-beige pb-6">
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
            Template Policy Document
          </p>
          <h1 className="mt-1 font-display text-4xl font-medium text-charcoal sm:text-5xl">
            Terms and Conditions
          </h1>
          <p className="mt-2 text-xs text-muted-brown">
            Draft Template · Requires Indian Legal Review Before Production Launch
          </p>
        </div>

        <LegalTemplateNotice />

        <section className="space-y-3 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            1. Demo Catalogue & Pre-Launch Notice
          </h2>
          <p>
            Products marked with a &ldquo;Demo&rdquo; badge represent sample
            editorial catalogue items provided to preview storefront
            functionality and do not constitute binding commercial offers until
            merchant KYC, statutory tax registration, and live payment keys are
            explicitly configured by the store operator.
          </p>
        </section>

        <section className="space-y-3 border-t border-beige pt-6 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            2. Pricing, Stock & Server Verification
          </h2>
          <p>
            All product prices are displayed in Indian Rupees (INR ₹). Final
            merchandise totals, coupon discounts, shipping charges, and variant
            stock availability are always re-verified on the server against the
            PostgreSQL catalogue prior to order confirmation.
          </p>
        </section>

        <section className="space-y-3 border-t border-beige pt-6 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            3. Payments & Order Confirmation
          </h2>
          <p>
            Online payments via Razorpay are restricted strictly to Test Mode
            (`rzp_test_*`) in the current application release. Verified payment
            capture relies on Razorpay webhook signature verification rather
            than client-side callbacks alone. Cash on Delivery (COD) orders are
            subject to configurable maximum value caps.
          </p>
        </section>

        <section className="space-y-3 border-t border-beige pt-6 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            4. Cancellations & Returns
          </h2>
          <p>
            Cancellation and return eligibility follow the storefront guidelines
            published in our{" "}
            <Link
              href="/return-refund-policy"
              className="text-charcoal underline"
            >
              Return &amp; Refund Policy
            </Link>
            .
          </p>
        </section>
      </div>
    </main>
  );
}
