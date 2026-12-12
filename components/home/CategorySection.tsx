import Image from "next/image";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { CatalogUnavailableState } from "@/components/product";
import { Badge } from "@/components/ui";
import { getCategories } from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";

export async function CategorySection() {
  const result = await safeCatalogQuery(() => getCategories());

  return (
    <section
      aria-labelledby="categories-heading"
      className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20 lg:px-8"
    >
      <div className="mb-8 flex flex-col gap-3 sm:mb-10 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              Shop by Department
            </p>
            <Badge variant="demo" size="sm">
              12 Departments
            </Badge>
          </div>
          <h2
            id="categories-heading"
            className="mt-1.5 font-display text-3xl font-medium tracking-tight text-charcoal sm:text-4xl"
          >
            Curated Worlds
          </h2>
        </div>

        <Link
          href="/shop"
          className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.12em] text-charcoal underline-offset-4 hover:underline w-fit"
        >
          <span>Shop All Products</span>
          <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      {!result.ok ? (
        <CatalogUnavailableState
          compact
          message={result.error.message}
          missingVars={result.error.missingVars}
        />
      ) : result.data.length === 0 ? (
        <div className="rounded-card border border-beige bg-pure-white p-8 text-center text-sm text-muted-brown">
          No categories found in Supabase yet. Run{" "}
          <code className="font-mono text-charcoal">supabase/seed.sql</code> to
          load the demo catalog.
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
          {result.data.map((category) => (
            <Link
              key={category.slug}
              href={category.href}
              className="group relative flex flex-col overflow-hidden rounded-card border border-beige/80 bg-pure-white transition-all duration-300 hover:-translate-y-0.5 hover:border-muted-brown hover:shadow-soft"
            >
              <div className="relative aspect-[3/4] w-full overflow-hidden bg-beige-soft">
                <Image
                  src={category.image}
                  alt={category.imageAlt}
                  fill
                  loading="lazy"
                  sizes="(max-width: 640px) 50vw, (max-width: 1024px) 25vw, 17vw"
                  className="object-cover transition-transform duration-500 ease-out group-hover:scale-[1.05]"
                />
                <div
                  aria-hidden="true"
                  className="absolute inset-0 bg-gradient-to-t from-charcoal/55 via-transparent to-transparent opacity-60 transition-opacity group-hover:opacity-80"
                />
                <span className="absolute right-2.5 top-2.5 inline-flex h-7 w-7 items-center justify-center rounded-full bg-warm-white/90 text-charcoal opacity-0 transition-all duration-300 group-hover:opacity-100">
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
              </div>

              <div className="flex flex-col gap-0.5 p-3">
                <h3 className="font-display text-lg font-medium leading-tight text-charcoal">
                  {category.name}
                </h3>
                <p className="text-[11px] text-muted-brown line-clamp-1">
                  {category.subtitle}
                </p>
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}
