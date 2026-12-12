import * as React from "react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import {
  CatalogUnavailableState,
  ProductCard,
  ProductGallery,
  ProductPurchasePanel,
  ProductReviewsSection,
  RecentlyViewedSection,
} from "@/components/product";
import { Breadcrumbs, Skeleton } from "@/components/ui";
import { SITE_CONFIG } from "@/data/site";
import {
  getAllProducts,
  getProductBySlug,
  getRelatedProducts,
  getReviewsByProductId,
} from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";

export async function generateStaticParams() {
  const result = await safeCatalogQuery(() => getAllProducts());
  if (!result.ok || result.data.length === 0) {
    return [{ slug: "__placeholder__" }];
  }
  return result.data.map((product) => ({ slug: product.slug }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  if (slug === "__placeholder__") return { title: "Product" };

  const result = await safeCatalogQuery(() => getProductBySlug(slug));
  if (!result.ok || !result.data) {
    return { title: "Product" };
  }

  const product = result.data;
  return {
    title: `${product.name} by ${product.brand}`,
    description: product.shortDescription,
    openGraph: {
      title: `${product.name} — ${SITE_CONFIG.name}`,
      description: product.shortDescription,
      type: "website",
      images: product.images.map((img) => ({
        url: img.url,
        alt: img.alt,
      })),
    },
  };
}

async function ProductDetailLoader({ slug }: { slug: string }) {
  const result = await safeCatalogQuery(async () => {
    const product = await getProductBySlug(slug);
    if (!product) return null;
    const [related, reviews] = await Promise.all([
      getRelatedProducts(product, 4),
      getReviewsByProductId(product.id),
    ]);
    return { product, related, reviews };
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

  const { product, related, reviews } = result.data;

  const siteUrl = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";
  const productJsonLd = {
    "@context": "https://schema.org",
    "@type": "Product",
    name: product.name,
    description: product.description,
    image: product.images.map((img) => `${siteUrl}${img.url}`),
    sku: product.variants[0]?.sku ?? product.id,
    brand: {
      "@type": "Brand",
      name: product.brand,
    },
    category: `${product.categoryName} > ${product.subcategoryName}`,
    offers: {
      "@type": "Offer",
      url: `${siteUrl}/product/${product.slug}`,
      priceCurrency: "INR",
      price: product.price,
      availability: product.inStock
        ? "https://schema.org/InStock"
        : "https://schema.org/OutOfStock",
    },
    aggregateRating: {
      "@type": "AggregateRating",
      ratingValue: product.rating,
      reviewCount: product.reviewCount,
    },
  };

  return (
    <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify(productJsonLd).replace(/</g, "\\u003c"),
        }}
      />

      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          {
            label: product.categoryName,
            href: `/category/${product.categorySlug}`,
          },
          ...(product.subcategorySlug
            ? [
                {
                  label: product.subcategoryName,
                  href: `/category/${product.categorySlug}/${product.subcategorySlug}`,
                },
              ]
            : []),
          { label: product.name },
        ]}
      />

      <div className="mt-8 grid gap-10 lg:grid-cols-12 lg:items-start">
        <div className="lg:col-span-6">
          <ProductGallery
            images={product.images}
            productName={product.name}
            badge={product.badge}
          />
        </div>

        <div className="flex flex-col gap-6 lg:col-span-6">
          <ProductPurchasePanel product={product} />

          {product.specifications.length > 0 && (
            <div className="rounded-card border border-beige bg-pure-white p-5">
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-[0.14em] text-charcoal">
                Product Specifications
              </h2>
              <table className="w-full border-collapse text-sm">
                <tbody className="divide-y divide-beige/70">
                  {product.specifications.map((spec) => (
                    <tr key={spec.label}>
                      <th
                        scope="row"
                        className="w-2/5 py-2.5 pr-4 text-left font-normal text-muted-brown align-top"
                      >
                        {spec.label}
                      </th>
                      <td className="py-2.5 text-right font-medium text-charcoal">
                        {spec.value}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <ProductReviewsSection
        productId={product.id}
        productName={product.name}
        averageRating={product.rating}
        reviewCount={product.reviewCount}
        initialReviews={reviews}
      />

      {related.length > 0 && (
        <section
          aria-labelledby="related-heading"
          className="mt-16 border-t border-beige pt-12"
        >
          <div className="mb-6">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              Curated Pairings
            </p>
            <h2
              id="related-heading"
              className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl"
            >
              More in {product.categoryName}
            </h2>
          </div>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {related.map((item) => (
              <ProductCard key={item.id} product={item} />
            ))}
          </div>
        </section>
      )}

      <RecentlyViewedSection currentProductId={product.id} />
    </main>
  );
}

export default async function ProductDetailPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  if (slug === "__placeholder__") {
    notFound();
  }

  return (
    <React.Suspense
      fallback={
        <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
          <div className="grid gap-10 lg:grid-cols-12">
            <Skeleton className="aspect-[3/4] w-full lg:col-span-6" />
            <div className="flex flex-col gap-4 lg:col-span-6">
              <Skeleton className="h-6 w-40" />
              <Skeleton className="h-12 w-3/4" />
              <Skeleton className="h-32 w-full" />
            </div>
          </div>
        </main>
      }
    >
      <ProductDetailLoader slug={slug} />
    </React.Suspense>
  );
}
