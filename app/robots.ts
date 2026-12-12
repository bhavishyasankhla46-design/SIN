import type { MetadataRoute } from "next";

export default function robots(): MetadataRoute.Robots {
  const baseUrl =
    process.env.NEXT_PUBLIC_SITE_URL?.trim().replace(/\/+$/, "") ||
    "http://localhost:3000";

  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: [
          "/admin",
          "/api/",
          "/account",
          "/checkout",
          "/orders",
          "/order/",
          "/auth/",
          "/design-system",
        ],
      },
    ],
    sitemap: `${baseUrl}/sitemap.xml`,
  };
}
