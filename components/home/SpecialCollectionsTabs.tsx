"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ProductCard } from "@/components/product";
import { SPECIAL_COLLECTIONS } from "@/data/catalog";
import { cn } from "@/lib/utils";
import type { CollectionKey, Product } from "@/types";

export function SpecialCollectionsTabs({ products }: { products: Product[] }) {
  const [activeKey, setActiveKey] =
    React.useState<CollectionKey>("new-arrivals");

  const activeCollection =
    SPECIAL_COLLECTIONS.find((c) => c.key === activeKey) ??
    SPECIAL_COLLECTIONS[0];

  const matchingProducts = React.useMemo(
    () =>
      products
        .filter((product) => product.collections.includes(activeKey))
        .slice(0, 4),
    [products, activeKey]
  );

  return (
    <>
      <div className="flex flex-wrap gap-2">
        <div
          role="tablist"
          aria-label="Special collections"
          className="flex flex-wrap gap-2"
        >
          {SPECIAL_COLLECTIONS.map((collection) => {
            const isSelected = collection.key === activeKey;
            return (
              <button
                key={collection.key}
                type="button"
                role="tab"
                aria-selected={isSelected}
                onClick={() => setActiveKey(collection.key)}
                className={cn(
                  "cursor-pointer rounded-editorial border px-3.5 py-2 text-xs font-medium uppercase tracking-[0.08em] transition-colors whitespace-nowrap",
                  isSelected
                    ? "border-charcoal bg-charcoal text-warm-white"
                    : "border-beige bg-pure-white text-charcoal/85 hover:border-muted-brown hover:text-charcoal"
                )}
              >
                {collection.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="my-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-muted-brown">
          {activeCollection.description}
        </p>
        <Link
          href={`/shop?collection=${activeCollection.key}`}
          className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.12em] text-charcoal underline-offset-4 hover:underline w-fit shrink-0"
        >
          <span>Explore {activeCollection.label}</span>
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      <div
        role="tabpanel"
        aria-label={activeCollection.label}
        className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4"
      >
        {matchingProducts.map((product) => (
          <ProductCard key={product.id} product={product} />
        ))}
      </div>
    </>
  );
}
