import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { CatalogUnavailableState, ProductCard } from "@/components/product";
import { Badge } from "@/components/ui";
import { getProducts } from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";

export async function TrendingSection() {
  const result = await safeCatalogQuery(() =>
    getProducts({ trendingOnly: true, limit: 4 })
  );

  return (
    <section
      aria-labelledby="trending-heading"
      className="border-t border-beige/70 bg-pure-white/60 py-16 sm:py-20"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="mb-8 flex flex-col gap-3 sm:mb-10 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="flex items-center gap-2.5">
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
                In Focus This Week
              </p>
              <Badge variant="demo" size="sm">
                Demo Catalog
              </Badge>
            </div>
            <h2
              id="trending-heading"
              className="mt-1.5 font-display text-3xl font-medium tracking-tight text-charcoal sm:text-4xl"
            >
              Trending Products
            </h2>
          </div>

          <Link
            href="/shop?collection=trending-now"
            className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.12em] text-charcoal underline-offset-4 hover:underline w-fit"
          >
            <span>Shop All Trending</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {!result.ok ? (
          <CatalogUnavailableState
            compact
            message={result.error.message}
            missingVars={result.error.missingVars}
          />
        ) : result.data.items.length === 0 ? (
          <div className="rounded-card border border-beige bg-pure-white p-8 text-center text-sm text-muted-brown">
            No trending products found in Supabase yet.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {result.data.items.map((product) => (
              <ProductCard key={product.id} product={product} />
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
