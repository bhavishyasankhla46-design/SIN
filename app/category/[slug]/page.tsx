import * as React from "react";
import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import {
  CatalogListingSkeleton,
  CatalogListingView,
  CatalogUnavailableState,
} from "@/components/product";
import {
  getCategories,
  getCategoryBySlug,
  getProducts,
} from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";

const LEGACY_CATEGORY_REDIRECTS: Record<string, string> = {
  men: "/category/fashion/men",
  women: "/category/fashion/women",
  "home-living": "/category/home-kitchen",
};

export async function generateStaticParams() {
  const result = await safeCatalogQuery(() => getCategories());
  if (!result.ok || result.data.length === 0) {
    return [{ slug: "__placeholder__" }];
  }

  return [
    ...result.data.map((category) => ({ slug: category.slug })),
    { slug: "men" },
    { slug: "women" },
    { slug: "home-living" },
  ];
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  if (slug === "__placeholder__") return { title: "Category" };
  const result = await safeCatalogQuery(() => getCategoryBySlug(slug));
  if (!result.ok || !result.data) return { title: "Category" };
  return {
    title: result.data.name,
    description: result.data.description,
  };
}

async function CategoryLoader({ slug }: { slug: string }) {
  const result = await safeCatalogQuery(async () => {
    const category = await getCategoryBySlug(slug);
    if (!category) return null;
    const { items: products } = await getProducts({
      categorySlug: category.slug,
      limit: 100,
    });
    return { category, products };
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

  const { category, products } = result.data;

  return (
    <CatalogListingView
      breadcrumbs={[
        { label: "Home", href: "/" },
        { label: "Shop All", href: "/shop" },
        { label: category.name },
      ]}
      eyebrow="Department"
      title={category.name}
      description={category.description}
      products={products}
      subcategories={category.subcategories}
      lockedCategorySlug={category.slug}
      basePath={`/category/${category.slug}`}
    />
  );
}

export default async function CategoryPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;

  if (slug === "__placeholder__") {
    notFound();
  }

  const redirectTarget = LEGACY_CATEGORY_REDIRECTS[slug];
  if (redirectTarget) {
    redirect(redirectTarget);
  }

  return (
    <React.Suspense fallback={<CatalogListingSkeleton />}>
      <CategoryLoader slug={slug} />
    </React.Suspense>
  );
}
