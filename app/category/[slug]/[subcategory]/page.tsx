import * as React from "react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import {
  CatalogListingSkeleton,
  CatalogListingView,
  CatalogUnavailableState,
} from "@/components/product";
import {
  getCategories,
  getCategoryBySlug,
  getProducts,
  getSubcategoryBySlug,
} from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";

export async function generateStaticParams() {
  const result = await safeCatalogQuery(() => getCategories());
  if (!result.ok || result.data.length === 0) {
    return [{ slug: "__placeholder__", subcategory: "__placeholder__" }];
  }

  const params = result.data.flatMap((category) =>
    category.subcategories.map((sub) => ({
      slug: category.slug,
      subcategory: sub.slug,
    }))
  );

  return params.length > 0
    ? params
    : [{ slug: "__placeholder__", subcategory: "__placeholder__" }];
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string; subcategory: string }>;
}): Promise<Metadata> {
  const { slug, subcategory } = await params;
  if (slug === "__placeholder__" || subcategory === "__placeholder__") {
    return { title: "Subcategory" };
  }

  const result = await safeCatalogQuery(async () => {
    const [category, sub] = await Promise.all([
      getCategoryBySlug(slug),
      getSubcategoryBySlug(slug, subcategory),
    ]);
    return { category, sub };
  });

  if (!result.ok || !result.data.category || !result.data.sub) {
    return { title: "Subcategory" };
  }

  return {
    title: `${result.data.sub.name} — ${result.data.category.name}`,
    description: result.data.sub.description,
  };
}

async function SubcategoryLoader({
  slug,
  subcategory,
}: {
  slug: string;
  subcategory: string;
}) {
  const result = await safeCatalogQuery(async () => {
    const [category, sub] = await Promise.all([
      getCategoryBySlug(slug),
      getSubcategoryBySlug(slug, subcategory),
    ]);
    if (!category || !sub) return null;

    const { items: products } = await getProducts({
      categorySlug: category.slug,
      subcategorySlug: sub.slug,
      limit: 100,
    });
    return { category, sub, products };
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

  if (!result.data) {
    notFound();
  }

  const { category, sub, products } = result.data;

  return (
    <CatalogListingView
      breadcrumbs={[
        { label: "Home", href: "/" },
        { label: "Shop All", href: "/shop" },
        { label: category.name, href: category.href },
        { label: sub.name },
      ]}
      eyebrow={`${category.name} · Subcategory`}
      title={sub.name}
      description={sub.description}
      products={products}
      subcategories={category.subcategories}
      lockedCategorySlug={category.slug}
      lockedSubcategorySlug={sub.slug}
      basePath={`/category/${category.slug}/${sub.slug}`}
    />
  );
}

export default async function SubcategoryPage({
  params,
}: {
  params: Promise<{ slug: string; subcategory: string }>;
}) {
  const { slug, subcategory } = await params;

  if (slug === "__placeholder__" || subcategory === "__placeholder__") {
    notFound();
  }

  return (
    <React.Suspense fallback={<CatalogListingSkeleton />}>
      <SubcategoryLoader slug={slug} subcategory={subcategory} />
    </React.Suspense>
  );
}
