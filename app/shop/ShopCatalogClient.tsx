"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { CatalogListingView } from "@/components/product";
import { SPECIAL_COLLECTIONS } from "@/data/catalog";
import type { Category, Product } from "@/types";

export interface ShopCatalogClientProps {
  categories: Category[];
  products: Product[];
}

export function ShopCatalogClient({
  categories,
  products,
}: ShopCatalogClientProps) {
  const searchParams = useSearchParams();
  const categoryParam = searchParams.get("category") ?? "";
  const collectionParam = searchParams.get("collection") ?? "";
  const rawQuery = (searchParams.get("q") ?? "").trim();

  const activeCollection = SPECIAL_COLLECTIONS.find(
    (c) => c.key === collectionParam
  );
  const activeCategory = categories.find((c) => c.slug === categoryParam);

  const title = activeCollection
    ? activeCollection.label
    : activeCategory
      ? activeCategory.name
      : rawQuery
        ? `Results for “${rawQuery}”`
        : "Shop All";

  const description = activeCollection
    ? activeCollection.description
    : activeCategory
      ? activeCategory.description
      : "Browse every curated department across Fashion, Electronics, Home & Kitchen, Beauty, and everyday essentials.";

  return (
    <CatalogListingView
      breadcrumbs={[
        { label: "Home", href: "/" },
        { label: "Shop All", href: "/shop" },
        ...(title !== "Shop All" ? [{ label: title }] : []),
      ]}
      eyebrow="VELZORA Storefront"
      title={title}
      description={description}
      products={products}
      categories={categories}
      basePath="/shop"
    />
  );
}
