import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { FOOTER_LINK_GROUPS, SOCIAL_LINKS } from "@/data/navigation";
import { SITE_CONFIG } from "@/data/site";
import { NewsletterForm } from "./NewsletterForm";
import { VelzoraLogo } from "./VelzoraLogo";

export function Footer() {
  return (
    <footer className="border-t border-charcoal bg-charcoal text-warm-white">
      <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8 lg:py-16">
        <div className="grid gap-10 lg:grid-cols-12">
          {/* Brand Info */}
          <div className="flex flex-col gap-5 lg:col-span-4">
            <Link href="/" className="inline-flex w-fit">
              <VelzoraLogo withSymbol withTagline size="md" tone="light" />
            </Link>

            <p className="max-w-sm text-sm leading-relaxed text-beige/85">
              Curated multi-category essentials across fashion, home objects,
              acoustics, and botanical care — crafted with warm minimalism for
              modern India.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              {SOCIAL_LINKS.map((social) => (
                <a
                  key={social.label}
                  href={social.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 rounded-editorial border border-warm-white/20 px-3 py-1.5 text-xs uppercase tracking-[0.08em] text-beige transition-colors hover:border-warm-white/60 hover:text-warm-white"
                >
                  <span>{social.label}</span>
                  <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
                </a>
              ))}
            </div>
          </div>

          {/* Link Columns */}
          <div className="grid grid-cols-2 gap-8 sm:grid-cols-3 lg:col-span-5">
            {FOOTER_LINK_GROUPS.map((group) => (
              <div key={group.heading} className="flex flex-col gap-3">
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-beige">
                  {group.heading}
                </p>
                <ul className="flex flex-col gap-2.5">
                  {group.links.map((item) => (
                    <li key={item.label}>
                      <Link
                        href={item.href}
                        className="text-sm text-warm-white/80 transition-colors hover:text-warm-white hover:underline underline-offset-4"
                      >
                        {item.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          {/* Newsletter */}
          <div className="flex flex-col gap-3 lg:col-span-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-beige">
              The VELZORA Dispatch
            </p>
            <p className="text-sm leading-relaxed text-beige/85">
              Receive notes on seasonal arrivals, private previews, and limited
              Indian editions.
            </p>
            <NewsletterForm tone="dark" idPrefix="footer-newsletter" />
          </div>
        </div>

        {/* Bottom Metadata Row */}
        <div className="mt-12 flex flex-col gap-3 border-t border-warm-white/15 pt-8 text-xs text-beige/75 sm:flex-row sm:items-center sm:justify-between">
          <p>
            © {SITE_CONFIG.copyrightYear} {SITE_CONFIG.name}.{" "}
            {SITE_CONFIG.tagline}
          </p>
          <div className="flex flex-wrap items-center gap-4 uppercase tracking-[0.12em]">
            <span>India First · INR (₹)</span>
            <span className="text-warm-white/30" aria-hidden="true">
              |
            </span>
            <span>Demo Catalog Preview</span>
          </div>
        </div>
      </div>
    </footer>
  );
}
