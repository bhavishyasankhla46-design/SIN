import type { Metadata } from "next";
import Link from "next/link";
import { LegalTemplateNotice } from "@/components/legal/LegalTemplateNotice";
import { Breadcrumbs } from "@/components/ui";

export const metadata: Metadata = {
  title: "Privacy Policy (Template)",
  description:
    "Template privacy practices explaining account, cart, address, payment reference handling, and customer data rights.",
};

export default function PrivacyPolicyPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Policies", href: "/policies" },
          { label: "Privacy Policy" },
        ]}
      />

      <div className="mt-6 flex flex-col gap-8">
        <div className="border-b border-beige pb-6">
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
            Template Policy Document
          </p>
          <h1 className="mt-1 font-display text-4xl font-medium text-charcoal sm:text-5xl">
            Privacy Policy
          </h1>
          <p className="mt-2 text-xs text-muted-brown">
            Draft Template · Requires Indian Legal Review Before Production Launch
          </p>
        </div>

        <LegalTemplateNotice />

        <section className="space-y-3 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            1. Information Collected
          </h2>
          <p>
            When you create an account, place an order, or submit a support
            inquiry, VELZORA stores only the details necessary to fulfill your
            order: full name, email address, Indian mobile number, delivery and
            billing addresses (including optional GSTIN), cart/wishlist items,
            and order history inside PostgreSQL protected by Supabase Row Level
            Security.
          </p>
        </section>

        <section className="space-y-3 border-t border-beige pt-6 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            2. Payment Data Handling
          </h2>
          <p>
            Card numbers, UPI credentials, and bank authentication tokens are
            handled directly inside Razorpay&apos;s hosted checkout interface.
            VELZORA stores only Razorpay order/payment reference IDs, HMAC
            signatures, and transaction statuses for reconciliation and refunds.
          </p>
        </section>

        <section className="space-y-3 border-t border-beige pt-6 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            3. Local Browser Storage & Cookies
          </h2>
          <p>
            Authentication sessions use secure HTTP-only cookies managed by
            `@supabase/ssr`. Guest shopping bag, wishlist, recent searches, and
            recently viewed product previews use local browser storage until you
            sign in.
          </p>
        </section>

        <section className="space-y-3 border-t border-beige pt-6 text-sm leading-relaxed text-muted-brown">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            4. Your Data Rights & Support
          </h2>
          <p>
            You may inspect and edit your profile and saved addresses anytime from{" "}
            <Link href="/account" className="text-charcoal underline">
              My Account
            </Link>{" "}
            or submit a privacy inquiry via{" "}
            <Link href="/contact" className="text-charcoal underline">
              Contact Us
            </Link>
            .
          </p>
        </section>
      </div>
    </main>
  );
}
