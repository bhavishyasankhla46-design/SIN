import Image from "next/image";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Badge } from "@/components/ui";
import { SITE_CONFIG } from "@/data/site";

export function HeroSection() {
  return (
    <section
      aria-label="Hero showcase"
      className="relative w-full overflow-hidden bg-charcoal text-warm-white"
    >
      {/* Full-bleed Editorial Image */}
      <div className="relative min-h-[76vh] w-full sm:min-h-[80vh] lg:min-h-[84vh]">
        <Image
          src="/images/editorial/hero.jpg"
          alt="Sunlit travertine interior with tailored sand linen coat and sculptural ceramic vessel"
          fill
          priority
          sizes="100vw"
          className="object-cover object-center"
        />

        {/* Editorial Contrast Gradient Scrim */}
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-t from-charcoal/85 via-charcoal/45 to-charcoal/20 sm:bg-gradient-to-r sm:from-charcoal/85 sm:via-charcoal/50 sm:to-transparent"
        />

        {/* Content Container */}
        <div className="relative z-10 mx-auto flex min-h-[76vh] max-w-7xl flex-col justify-end px-4 py-14 sm:min-h-[80vh] sm:justify-center sm:px-6 lg:min-h-[84vh] lg:px-8">
          <div className="velzora-fade-up max-w-2xl">
            <div className="mb-5 flex flex-wrap items-center gap-2.5">
              <Badge
                variant="outline"
                size="md"
                className="border-warm-white/35 bg-charcoal/45 text-warm-white backdrop-blur-xs"
              >
                Curated Multi-Category · INR ₹
              </Badge>
              <Badge
                variant="demo"
                size="md"
                className="border-beige/50 bg-charcoal/55 text-beige backdrop-blur-xs"
              >
                Demo Storefront
              </Badge>
            </div>

            <h1 className="font-display text-4xl font-normal leading-[1.03] tracking-tight text-warm-white sm:text-6xl lg:text-7xl">
              Discover More.
              <br />
              Live Better.
            </h1>

            <p className="mt-5 max-w-xl text-sm leading-relaxed text-warm-white/90 sm:text-base lg:text-lg">
              {SITE_CONFIG.tagline} Explore tailored Indian and global fashion,
              architectural audio, travertine home objects, and botanical care —
              curated under one refined roof.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3.5">
              <Link
                href="/shop"
                className="inline-flex h-12 items-center justify-center gap-2 rounded-editorial bg-warm-white px-7 text-xs font-medium uppercase tracking-[0.12em] text-charcoal transition-colors hover:bg-beige focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-warm-white"
              >
                <span>Shop Now</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>

              <a
                href="#special-collections"
                className="inline-flex h-12 items-center justify-center rounded-editorial border border-warm-white/55 bg-charcoal/35 px-7 text-xs font-medium uppercase tracking-[0.12em] text-warm-white backdrop-blur-xs transition-colors hover:bg-warm-white/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-warm-white"
              >
                Explore Collections
              </a>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
