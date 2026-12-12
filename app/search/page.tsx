import * as React from "react";
import type { Metadata } from "next";
import {
  CatalogListingSkeleton,
  CatalogUnavailableState,
} from "@/components/product";
import { getAllProducts, getCategories } from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";
import { SearchResultsClient } from "./SearchResultsClient";

export const metadata: Metadata = {
  title: "Search",
  description:
    "Search VELZORA across 12 departments with instant filtering by price, brand, rating, size, color, and discount.",
};

async function SearchResultsLoader() {
  const result = await safeCatalogQuery(async () => {
    const [categories, products] = await Promise.all([
      getCategories(),
      getAllProducts(),
    ]);
    return { categories, products };
  });

  if (!result.ok) {
    return (
      <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <CatalogUnavailableState
          message={result.error.message}
          missingVars={result.error.missingVars}
        />
      </main>
    );
  }

  return (
    <SearchResultsClient
      categories={result.data.categories}
      products={result.data.products}
    />
  );
}

export default function SearchPage() {
  return (
    <React.Suspense fallback={<CatalogListingSkeleton />}>
      <SearchResultsLoader />
    </React.Suspense>
  );
}
