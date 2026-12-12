import type { Metadata } from "next";
import Link from "next/link";
import { Breadcrumbs } from "@/components/ui";
import { SITE_CONFIG } from "@/data/site";

export const metadata: Metadata = {
  title: "About Us",
  description:
    "Discover VELZORA's editorial craftsmanship philosophy, multi-category curation, and India-first INR storefront design.",
};

export default function AboutPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8 lg:py-16">
      <Breadcrumbs items={[{ label: "Home", href: "/" }, { label: "About" }]} />

      <div className="mt-8 flex flex-col gap-10">
        <section>
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
            Our Philosophy
          </p>
          <h1 className="mt-2 font-display text-4xl font-medium text-charcoal sm:text-5xl">
            {SITE_CONFIG.tagline}
          </h1>
          <p className="mt-4 text-base leading-relaxed text-muted-brown">
            VELZORA brings together considered apparel, tactile home objects,
            architectural personal audio, and botanical skincare into a single
            calm editorial storefront designed first for India in INR (₹).
          </p>
        </section>

        <section id="craft" className="border-t border-beige pt-8">
          <h2 className="font-display text-2xl font-medium text-charcoal sm:text-3xl">
            Editorial Craft & Materials
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-muted-brown sm:text-base">
            Every collection prioritizes natural fibres, honed stone, matte
            anodized metals, and small-batch formulations designed to age with
            quiet elegance.
          </p>
        </section>

        <section id="careers" className="border-t border-beige pt-8">
          <h2 className="font-display text-2xl font-medium text-charcoal sm:text-3xl">
            Careers & Collaborations
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-muted-brown sm:text-base">
            We partner with independent Indian weavers, ceramic studios, and
            product designers. Reach out via our support page to connect with
            our curation desk.
          </p>
          <Link
            href="/contact"
            className="mt-5 inline-flex h-10 items-center justify-center rounded-editorial bg-charcoal px-5 text-xs font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90"
          >
            Contact Us
          </Link>
        </section>
      </div>
    </main>
  );
}
