"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Search } from "lucide-react";
import { saveRecentSearch } from "@/components/layout/HeaderSearch";
import { CatalogListingView } from "@/components/product";
import { Button } from "@/components/ui";
import type { Category, Product } from "@/types";

export interface SearchResultsClientProps {
  categories: Category[];
  products: Product[];
}

export function SearchResultsClient({
  categories,
  products,
}: SearchResultsClientProps) {
  const searchParams = useSearchParams();
  const router = useRouter();
  const initialQuery = searchParams.get("q") ?? "";
  const [draftQuery, setDraftQuery] = React.useState(initialQuery);

  const handleSearchBarSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const trimmed = draftQuery.trim();
    if (trimmed) {
      saveRecentSearch(trimmed);
    }
    const nextParams = new URLSearchParams(searchParams.toString());
    if (trimmed) {
      nextParams.set("q", trimmed);
    } else {
      nextParams.delete("q");
    }
    const qs = nextParams.toString();
    router.push(qs ? `/search?${qs}` : "/search");
  };

  const trimmedActive = initialQuery.trim();

  return (
    <div>
      <div className="border-b border-beige bg-pure-white/70">
        <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          <form
            onSubmit={handleSearchBarSubmit}
            role="search"
            className="flex flex-col gap-3 sm:flex-row sm:items-center"
          >
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-brown"
                aria-hidden="true"
              />
              <input
                type="search"
                value={draftQuery}
                onChange={(event) => setDraftQuery(event.target.value)}
                placeholder="Search products, brands, or categories (e.g. linen, saffron, headphones)..."
                aria-label="Search VELZORA catalog"
                className="h-11 w-full rounded-editorial border border-beige bg-pure-white pl-10 pr-4 text-sm text-charcoal placeholder:text-muted-brown focus:border-charcoal focus:outline-none"
              />
            </div>
            <Button type="submit" variant="primary" size="md">
              Search
            </Button>
          </form>
        </div>
      </div>

      <CatalogListingView
        breadcrumbs={[
          { label: "Home", href: "/" },
          { label: "Search", href: "/search" },
          ...(trimmedActive ? [{ label: `“${trimmedActive}”` }] : []),
        ]}
        eyebrow="Catalog Search"
        title={trimmedActive ? `Results for “${trimmedActive}”` : "Search VELZORA"}
        description={
          trimmedActive
            ? "Refine your search with price, brand, category, rating, color, size, availability, and discount filters."
            : "Type a keyword above or combine filters below to explore all 76 demo products."
        }
        products={products}
        categories={categories}
        basePath="/search"
        emptyTitle={
          trimmedActive
            ? `No results found for “${trimmedActive}”`
            : "No matching products found"
        }
        emptyDescription="Check your spelling, try a shorter keyword like “linen” or “ceramic”, or clear active filters."
      />
    </div>
  );
}
