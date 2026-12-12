import Image from "next/image";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { PROMO_BANNERS } from "@/data/catalog";
import { isSupabaseConfigured } from "@/lib/supabase/env";
import { createSupabasePublicServerClient } from "@/lib/supabase/server";
import { cn } from "@/lib/utils";
import type { PromoBannerItem } from "@/types";

async function loadPromoBanners(): Promise<PromoBannerItem[]> {
  if (!isSupabaseConfigured()) {
    return PROMO_BANNERS;
  }

  try {
    const supabase = createSupabasePublicServerClient();
    const { data, error } = await supabase
      .from("promotional_banners")
      .select(
        "id, eyebrow, title, description, cta_label, cta_href, image_url, image_alt, theme"
      )
      .eq("is_active", true)
      .order("sort_order", { ascending: true })
      .order("created_at", { ascending: true });

    if (error || !data || data.length === 0) {
      return PROMO_BANNERS;
    }

    return data.map((row) => ({
      id: row.id,
      eyebrow: row.eyebrow,
      title: row.title,
      description: row.description,
      ctaLabel: row.cta_label,
      ctaHref: row.cta_href,
      image: row.image_url,
      imageAlt: row.image_alt,
      theme: row.theme === "light" ? "light" : "dark",
    }));
  } catch {
    return PROMO_BANNERS;
  }
}

export async function PromoBannersSection() {
  const banners = await loadPromoBanners();

  return (
    <section
      aria-label="Promotional offers"
      className="border-t border-beige/70 bg-pure-white/60 py-16 sm:py-20"
    >
      <div className="mx-auto grid max-w-7xl gap-6 px-4 sm:px-6 lg:grid-cols-2 lg:px-8">
        {banners.map((banner) => {
          const isDark = banner.theme === "dark";
          return (
            <div
              key={banner.id}
              className={cn(
                "group grid overflow-hidden rounded-card border sm:grid-cols-12",
                isDark
                  ? "border-charcoal bg-charcoal text-warm-white"
                  : "border-beige bg-warm-white text-charcoal"
              )}
            >
              <div className="flex flex-col justify-between gap-6 p-6 sm:col-span-7 sm:p-8">
                <div>
                  <p
                    className={cn(
                      "text-[11px] font-semibold uppercase tracking-[0.16em]",
                      isDark ? "text-beige" : "text-muted-brown"
                    )}
                  >
                    {banner.eyebrow}
                  </p>
                  <h3 className="mt-2 font-display text-2xl font-medium leading-snug sm:text-3xl">
                    {banner.title}
                  </h3>
                  <p
                    className={cn(
                      "mt-3 text-sm leading-relaxed",
                      isDark ? "text-warm-white/80" : "text-muted-brown"
                    )}
                  >
                    {banner.description}
                  </p>
                </div>

                <Link
                  href={banner.ctaHref}
                  className={cn(
                    "inline-flex h-10 w-fit items-center gap-2 rounded-editorial px-5 text-xs font-medium uppercase tracking-[0.1em] transition-colors",
                    isDark
                      ? "bg-warm-white text-charcoal hover:bg-beige"
                      : "bg-charcoal text-warm-white hover:bg-charcoal/90"
                  )}
                >
                  <span>{banner.ctaLabel}</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>

              <div className="relative min-h-56 overflow-hidden bg-beige-soft sm:col-span-5">
                <Image
                  src={banner.image}
                  alt={banner.imageAlt}
                  fill
                  loading="lazy"
                  sizes="(max-width: 1024px) 100vw, 25vw"
                  className="object-cover transition-transform duration-500 ease-out group-hover:scale-[1.04]"
                />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
