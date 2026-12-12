import type { Metadata } from "next";
import Link from "next/link";
import { Clock, MapPin, ShieldCheck } from "lucide-react";
import { ContactFormClient } from "@/components/support/ContactFormClient";
import { Breadcrumbs } from "@/components/ui";

export const metadata: Metadata = {
  title: "Contact Us",
  description:
    "Reach the VELZORA Customer Concierge in India for order tracking, product sizing, returns, and general inquiries.",
};

export default function ContactPage() {
  return (
    <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Support", href: "/support" },
          { label: "Contact Us" },
        ]}
      />

      <div className="mt-4 border-b border-beige pb-6">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
          Customer Care · India
        </p>
        <h1 className="mt-1 font-display text-4xl font-medium text-charcoal sm:text-5xl">
          Contact Us
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-brown sm:text-base">
          Questions about sizing, an active order, or return pickup? Send a note
          below or browse common answers in our FAQ.
        </p>
      </div>

      <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <ContactFormClient />
        </div>

        <aside className="flex flex-col gap-5 lg:col-span-5">
          <div className="rounded-card border border-beige bg-pure-white p-6">
            <h2 className="font-display text-2xl font-medium text-charcoal">
              Desk Details (Template)
            </h2>
            <ul className="mt-4 flex flex-col gap-4 text-sm text-muted-brown">
              <li className="flex items-start gap-3">
                <MapPin
                  className="mt-0.5 h-4 w-4 shrink-0 text-charcoal"
                  aria-hidden="true"
                />
                <span>
                  VELZORA Retail Operations (India-First Storefront)
                  <br />
                  Maharashtra Hub — Demo Address Placeholder
                </span>
              </li>
              <li className="flex items-start gap-3">
                <Clock
                  className="mt-0.5 h-4 w-4 shrink-0 text-charcoal"
                  aria-hidden="true"
                />
                <span>
                  Monday – Saturday · 10:00 AM to 6:30 PM IST
                </span>
              </li>
              <li className="flex items-start gap-3">
                <ShieldCheck
                  className="mt-0.5 h-4 w-4 shrink-0 text-charcoal"
                  aria-hidden="true"
                />
                <span>
                  Never share OTPs, card CVVs, or UPI PINs with any support
                  representative.
                </span>
              </li>
            </ul>
          </div>

          <div className="rounded-card border border-beige bg-warm-white p-6">
            <h3 className="font-display text-xl font-medium text-charcoal">
              Self-Service Shortcuts
            </h3>
            <div className="mt-4 flex flex-col gap-2.5">
              <Link
                href="/orders"
                className="rounded-editorial border border-beige bg-pure-white px-4 py-2.5 text-xs font-medium uppercase tracking-[0.1em] text-charcoal hover:border-charcoal"
              >
                Track Orders & Request Return &rarr;
              </Link>
              <Link
                href="/faq"
                className="rounded-editorial border border-beige bg-pure-white px-4 py-2.5 text-xs font-medium uppercase tracking-[0.1em] text-charcoal hover:border-charcoal"
              >
                Read Frequently Asked Questions &rarr;
              </Link>
            </div>
          </div>
        </aside>
      </div>
    </main>
  );
}
