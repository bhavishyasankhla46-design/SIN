import * as React from "react";
import type { Metadata } from "next";
import {
  CatalogListingSkeleton,
  CatalogUnavailableState,
} from "@/components/product";
import { getAllProducts, getCategories } from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";
import { ShopCatalogClient } from "./ShopCatalogClient";

export const metadata: Metadata = {
  title: "Shop All",
  description:
    "Explore VELZORA's full multi-category catalog in INR across fashion, electronics, home & kitchen, beauty, and everyday essentials.",
};

async function ShopCatalogLoader() {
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
    <ShopCatalogClient
      categories={result.data.categories}
      products={result.data.products}
    />
  );
}

export default function ShopPage() {
  return (
    <React.Suspense fallback={<CatalogListingSkeleton />}>
      <ShopCatalogLoader />
    </React.Suspense>
  );
}
