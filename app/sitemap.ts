import type { MetadataRoute } from "next";
import { getAllProducts, getCategories } from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const baseUrl =
    process.env.NEXT_PUBLIC_SITE_URL?.trim().replace(/\/+$/, "") ||
    "http://localhost:3000";
  const now = new Date();

  const staticRoutes = [
    "",
    "/shop",
    "/search",
    "/about",
    "/contact",
    "/faq",
    "/support",
    "/policies",
    "/privacy-policy",
    "/terms",
    "/return-refund-policy",
  ];

  const entries: MetadataRoute.Sitemap = staticRoutes.map((route) => ({
    url: `${baseUrl}${route}`,
    lastModified: now,
    changeFrequency: route === "" || route === "/shop" ? "daily" : "monthly",
    priority: route === "" ? 1.0 : route === "/shop" ? 0.9 : 0.6,
  }));

  const catalogResult = await safeCatalogQuery(async () => {
    const [categories, products] = await Promise.all([
      getCategories(),
      getAllProducts(),
    ]);
    return { categories, products };
  });

  if (catalogResult.ok) {
    for (const category of catalogResult.data.categories) {
      entries.push({
        url: `${baseUrl}/category/${category.slug}`,
        lastModified: now,
        changeFrequency: "weekly",
        priority: 0.8,
      });

      for (const sub of category.subcategories) {
        entries.push({
          url: `${baseUrl}/category/${category.slug}/${sub.slug}`,
          lastModified: now,
          changeFrequency: "weekly",
          priority: 0.7,
        });
      }
    }

    for (const product of catalogResult.data.products) {
      entries.push({
        url: `${baseUrl}/product/${product.slug}`,
        lastModified: now,
        changeFrequency: "weekly",
        priority: 0.8,
      });
    }
  }

  return entries;
}
