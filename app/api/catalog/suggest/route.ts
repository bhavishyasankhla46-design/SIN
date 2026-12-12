import { NextResponse } from "next/server";
import { getCategories, getProducts } from "@/lib/repositories";
import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { isSupabaseError } from "@/lib/supabase";

export async function GET(request: Request) {
  const ip = await getClientIp();
  const limit = checkRateLimit(`catalog_suggest:${ip}`, {
    maxRequests: 90,
    windowMs: 60_000,
  });
  if (!limit.allowed) {
    return NextResponse.json(
      { error: formatRetryAfterMessage(limit.retryAfterSeconds) },
      { status: 429 }
    );
  }

  const { searchParams } = new URL(request.url);
  const query = (searchParams.get("q") ?? "").trim().toLowerCase();

  try {
    const [categories, paginated] = await Promise.all([
      getCategories(),
      getProducts({ search: query, limit: 8 }),
    ]);

    const matchingCategories = query
      ? categories.flatMap((cat) => {
          const matches: {
            label: string;
            subtitle: string;
            href: string;
          }[] = [];
          if (cat.name.toLowerCase().includes(query)) {
            matches.push({
              label: cat.name,
              subtitle: "Department",
              href: cat.href,
            });
          }
          for (const sub of cat.subcategories) {
            if (sub.name.toLowerCase().includes(query)) {
              matches.push({
                label: `${cat.name} · ${sub.name}`,
                subtitle: "Subcategory",
                href: sub.href,
              });
            }
          }
          return matches;
        })
      : categories.slice(0, 4).map((cat) => ({
          label: cat.name,
          subtitle: cat.subtitle,
          href: cat.href,
        }));

    const brandSet = new Set<string>();
    if (query) {
      for (const product of paginated.items) {
        if (product.brand.toLowerCase().includes(query)) {
          brandSet.add(product.brand);
        }
      }
    }

    return NextResponse.json({
      configured: true,
      categories: matchingCategories.slice(0, 4),
      brands: Array.from(brandSet).slice(0, 3),
      products: query
        ? paginated.items.slice(0, 5).map((p) => ({
            id: p.id,
            slug: p.slug,
            name: p.name,
            brand: p.brand,
            categoryName: p.categoryName,
            price: p.price,
            image: p.image,
          }))
        : [],
    });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        {
          configured: false,
          error: err.message,
          missingVars: err.missingVars,
          categories: [],
          brands: [],
          products: [],
        },
        { status: 503 }
      );
    }

    return NextResponse.json(
      {
        configured: false,
        error: "Unable to query search suggestions.",
        categories: [],
        brands: [],
        products: [],
      },
      { status: 500 }
    );
  }
}
