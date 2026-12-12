import type { Metadata } from "next";
import Link from "next/link";
import { FaqAccordion, type FaqEntry } from "@/components/support/FaqAccordion";
import { Breadcrumbs } from "@/components/ui";

export const metadata: Metadata = {
  title: "Frequently Asked Questions (FAQ)",
  description:
    "Answers covering Indian PIN-code shipping, INR pricing, Razorpay Test Mode & COD payments, cancellations, and 7-day returns.",
};

const FAQ_ITEMS: FaqEntry[] = [
  {
    id: "ship-1",
    category: "Shipping & Delivery",
    question: "What are the delivery charges and free-shipping threshold?",
    answer:
      "Standard Courier shipping across serviceable Indian PIN codes is ₹149 and becomes complimentary when your net merchandise subtotal (after coupon discount) reaches ₹2,999 or more. Optional Express Air Delivery is ₹249 flat.",
  },
  {
    id: "ship-2",
    category: "Shipping & Delivery",
    question: "How long does Indian delivery take?",
    answer:
      "Standard Courier dispatches typically arrive within 3–6 business days depending on your destination PIN code. Express Air Delivery estimates 1–2 business days for metro and tier-1 cities.",
  },
  {
    id: "pay-1",
    category: "Payments & Pricing",
    question: "Which payment methods are supported?",
    answer:
      "VELZORA supports UPI (Google Pay, PhonePe, BHIM), Debit & Credit Cards, and Net Banking through Razorpay (configured strictly in Test Mode in this build), alongside Cash on Delivery (COD) for eligible orders up to ₹15,000.",
  },
  {
    id: "pay-2",
    category: "Payments & Pricing",
    question: "Why does Razorpay say Test Mode on checkout?",
    answer:
      "This deployment intentionally restricts Razorpay keys to Test Mode (`rzp_test_*`) while previewing the storefront. Payment confirmation is finalized exclusively through verified Razorpay webhooks rather than browser success callbacks.",
  },
  {
    id: "pay-3",
    category: "Payments & Pricing",
    question: "Are all prices inclusive of GST in INR?",
    answer:
      "Displayed INR prices reflect item-level MRP estimates with HSN GST breakdowns shown cleanly in the bag, checkout, and printable order summary as reference placeholders prior to statutory tax-counsel review.",
  },
  {
    id: "ret-1",
    category: "Returns & Cancellations",
    question: "When can I cancel an order?",
    answer:
      "Signed-in customers can request order cancellation from My Orders (/orders) while an order is in Pending, Confirmed, or Processing status before shipment. Once approved by an administrator, inventory restores atomically.",
  },
  {
    id: "ret-2",
    category: "Returns & Cancellations",
    question: "How do returns and refunds work?",
    answer:
      "Eligible Delivered orders can submit a return request within 7 days of delivery from your Order Details page. After administrator approval and pickup confirmation, stock restores cleanly and prepaid Razorpay refunds return to the original payment instrument.",
  },
  {
    id: "acc-1",
    category: "Account & Admin",
    question: "What happens to my guest bag items when I sign in?",
    answer:
      "Items added to your shopping bag or wishlist as a guest are stored in browser local storage and automatically merge into your authenticated Supabase account cart and wishlist upon signing in.",
  },
];

export default function FaqPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Support", href: "/support" },
          { label: "FAQ" },
        ]}
      />

      <div className="mt-4 border-b border-beige pb-6">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
          Help Center
        </p>
        <h1 className="mt-1 font-display text-4xl font-medium text-charcoal sm:text-5xl">
          Frequently Asked Questions
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-brown sm:text-base">
          Clear answers on delivery, Razorpay INR checkout, COD limits, and
          cancellations or returns.
        </p>
      </div>

      <div className="mt-8">
        <FaqAccordion items={FAQ_ITEMS} />
      </div>

      <div className="mt-10 flex flex-wrap items-center justify-between gap-4 rounded-card border border-beige bg-pure-white p-6">
        <div>
          <h2 className="font-display text-2xl font-medium text-charcoal">
            Still need assistance?
          </h2>
          <p className="mt-1 text-sm text-muted-brown">
            Send a direct inquiry with your order number to our support desk.
          </p>
        </div>
        <Link
          href="/contact"
          className="inline-flex h-11 items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.12em] text-warm-white hover:bg-charcoal/90"
        >
          Contact Us
        </Link>
      </div>
    </main>
  );
}
