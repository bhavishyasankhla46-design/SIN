import type { Metadata } from "next";
import Link from "next/link";
import { LegalTemplateNotice } from "@/components/legal/LegalTemplateNotice";
import { Breadcrumbs } from "@/components/ui";
import { ORDER_POLICY_CONFIG } from "@/lib/config/commerce";

export const metadata: Metadata = {
  title: "Return and Refund Policy (Template)",
  description:
    "Template eligibility criteria for cancellations prior to dispatch, 7-day returns after delivery, and INR refund processing.",
};

export default function ReturnRefundPolicyPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Policies", href: "/policies" },
          { label: "Return & Refund Policy" },
        ]}
      />

      <div className="mt-6 flex flex-col gap-8">
        <div className="border-b border-beige pb-6">
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
            Template Policy Document
          </p>
          <h1 className="mt-1 font-display text-4xl font-medium text-charcoal sm:text-5xl">
            Return and Refund Policy
          </h1>
          <p className="mt-2 text-xs text-muted-brown">
            Draft Template · Requires Indian Legal Review Before Production Launch
          </p>
        </div>

        <LegalTemplateNotice />

        <section className="space-y-3 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            1. Cancellation Before Dispatch
          </h2>
          <p>
            Orders may be submitted for cancellation from{" "}
            <Link href="/orders" className="text-charcoal underline">
              My Orders
            </Link>{" "}
            while in <strong>Pending</strong>, <strong>Confirmed</strong>, or{" "}
            <strong>Processing</strong> states prior to courier dispatch. Once an
            administrator approves the request, reserved inventory is restored
            atomically.
          </p>
        </section>

        <section className="space-y-3 border-t border-beige pt-6 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            2. {ORDER_POLICY_CONFIG.returnWindowDays}-Day Return Window
          </h2>
          <p>
            Delivered orders are eligible for a return request within{" "}
            <strong>{ORDER_POLICY_CONFIG.returnWindowDays} days</strong> of the
            recorded delivery timestamp, provided items remain unused, with
            original tags, boxes, and seals intact. Final hygiene/perishable
            exceptions must be specified by your legal team prior to launch.
          </p>
        </section>

        <section className="space-y-3 border-t border-beige pt-6 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            3. Refund Settlement
          </h2>
          <p>
            Prepaid online orders refunded after approval or cancellation settle
            to the original UPI/Card/Netbanking instrument used at checkout (and
            reflect webhook `refund.processed` reconciliation). Cash on Delivery
            orders not yet collected are marked cancelled without charge.
          </p>
        </section>
      </div>
    </main>
  );
}
