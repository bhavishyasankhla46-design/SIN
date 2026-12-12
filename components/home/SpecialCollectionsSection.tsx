import { CatalogUnavailableState } from "@/components/product";
import { Badge } from "@/components/ui";
import { getAllProducts } from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";
import { SpecialCollectionsTabs } from "./SpecialCollectionsTabs";

export async function SpecialCollectionsSection() {
  const result = await safeCatalogQuery(() => getAllProducts());

  return (
    <section
      id="special-collections"
      aria-labelledby="collections-heading"
      className="scroll-mt-20 border-t border-beige/70 bg-warm-white py-16 sm:py-20"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="mb-6 border-b border-beige pb-6">
          <div className="flex items-center gap-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              Special Collections
            </p>
            <Badge variant="demo" size="sm">
              Demo Edit
            </Badge>
          </div>
          <h2
            id="collections-heading"
            className="mt-1.5 font-display text-3xl font-medium tracking-tight text-charcoal sm:text-4xl"
          >
            Curated For Every Moment
          </h2>
        </div>

        {!result.ok ? (
          <CatalogUnavailableState
            compact
            message={result.error.message}
            missingVars={result.error.missingVars}
          />
        ) : (
          <SpecialCollectionsTabs products={result.data} />
        )}
      </div>
    </section>
  );
}
