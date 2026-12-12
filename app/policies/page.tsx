import type { Metadata } from "next";
import Link from "next/link";
import { LegalTemplateNotice } from "@/components/legal/LegalTemplateNotice";
import { Breadcrumbs } from "@/components/ui";

export const metadata: Metadata = {
  title: "Store Policies (Template)",
  description:
    "Overview of shipping, 7-day returns, privacy, terms, and INR GST placeholder policies (template pending legal review).",
};

export default function PoliciesPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8 lg:py-16">
      <Breadcrumbs
        items={[{ label: "Home", href: "/" }, { label: "Policies" }]}
      />

      <div className="mt-8 flex flex-col gap-10">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
            Store Policies
          </p>
          <h1 className="mt-2 font-display text-4xl font-medium text-charcoal sm:text-5xl">
            Shipping, Returns & Privacy
          </h1>
          <div className="mt-4 flex flex-wrap gap-2 text-xs">
            <Link href="/privacy-policy" className="rounded-editorial border border-beige bg-pure-white px-3 py-1.5 text-charcoal hover:border-charcoal">
              Full Privacy Policy
            </Link>
            <Link href="/terms" className="rounded-editorial border border-beige bg-pure-white px-3 py-1.5 text-charcoal hover:border-charcoal">
              Terms &amp; Conditions
            </Link>
            <Link href="/return-refund-policy" className="rounded-editorial border border-beige bg-pure-white px-3 py-1.5 text-charcoal hover:border-charcoal">
              Return &amp; Refund Policy
            </Link>
          </div>
        </div>

        <LegalTemplateNotice />

        <section id="shipping" className="scroll-mt-24 border-t border-beige pt-6">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            Shipping & Delivery (India)
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-muted-brown">
            Eligible orders above ₹2,999 qualify for complimentary standard
            delivery across serviceable Indian PIN codes. Dispatch timelines vary
            between 2–5 business days depending on region.
          </p>
        </section>

        <section id="returns" className="scroll-mt-24 border-t border-beige pt-6">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            Returns & Refunds
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-muted-brown">
            Unused items may be requested for return within 7 days of recorded
            delivery from your Order Details page. Approved prepaid refunds
            return to the original Razorpay payment instrument.
          </p>
        </section>

        <section id="gst" className="scroll-mt-24 border-t border-beige pt-6">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            INR Pricing & GST
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-muted-brown">
            All catalog prices are displayed in Indian Rupees (₹) using the
            Indian numbering system. Applicable GST details will appear clearly
            at checkout and on order summaries.
          </p>
        </section>

        <section id="privacy" className="scroll-mt-24 border-t border-beige pt-6">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            Privacy Policy
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-muted-brown">
            In this demo storefront phase, bag and wishlist items remain solely
            in your browser&apos;s local storage. Account and checkout data
            persistence will be protected via Supabase Row Level Security in
            subsequent phases.
          </p>
        </section>

        <section id="terms" className="scroll-mt-24 border-t border-beige pt-6">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            Terms of Service
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-muted-brown">
            Sample catalog listings labeled “Demo” are placeholder editorial
            items for storefront preview and do not constitute binding offers for
            sale until live commerce keys are configured.
          </p>
        </section>
      </div>
    </main>
  );
}
