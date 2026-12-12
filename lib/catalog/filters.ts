import { calculateDiscountPercent } from "@/lib/format";
import type { ProductSortOption } from "@/lib/repositories/types";
import type { Product } from "@/types";

export interface CatalogFilterState {
  q: string;
  category: string;
  subcategory: string;
  collection: string;
  minPrice?: number;
  maxPrice?: number;
  brands: string[];
  minRating?: number;
  colors: string[];
  sizes: string[];
  inStockOnly: boolean;
  minDiscount?: number;
  sort: ProductSortOption;
}

export interface CatalogFilterFacets {
  brands: string[];
  colors: { name: string; hex?: string }[];
  sizes: string[];
  minAvailablePrice: number;
  maxAvailablePrice: number;
}

export const SORT_OPTIONS: { label: string; value: ProductSortOption }[] = [
  { label: "Sort: Popularity", value: "popularity" },
  { label: "New Arrivals", value: "newest" },
  { label: "Price: Low to High", value: "price-asc" },
  { label: "Price: High to Low", value: "price-desc" },
  { label: "Best Rated", value: "rating-desc" },
  { label: "Biggest Discount", value: "discount-desc" },
];

export const PRICE_PRESETS = [
  { label: "Under ₹2,000", min: undefined, max: 2000 },
  { label: "₹2,000 – ₹5,000", min: 2000, max: 5000 },
  { label: "₹5,000 – ₹15,000", min: 5000, max: 15000 },
  { label: "Above ₹15,000", min: 15000, max: undefined },
] as const;

export const RATING_OPTIONS = [
  { label: "4.5★ & above", value: 4.5 },
  { label: "4.0★ & above", value: 4.0 },
] as const;

export const DISCOUNT_OPTIONS = [
  { label: "10% & above", value: 10 },
  { label: "15% & above", value: 15 },
  { label: "20% & above", value: 20 },
] as const;

function splitList(raw: string | null): string[] {
  if (!raw) return [];
  return raw
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean);
}

function parseOptionalNumber(raw: string | null): number | undefined {
  if (!raw) return undefined;
  const num = Number(raw);
  return Number.isFinite(num) && num >= 0 ? num : undefined;
}

export function parseCatalogSearchParams(
  searchParams: URLSearchParams,
  overrides?: Partial<Pick<CatalogFilterState, "category" | "subcategory">>
): CatalogFilterState {
  const sortParam = searchParams.get("sort") as ProductSortOption | null;
  const validSorts: ProductSortOption[] = [
    "popularity",
    "newest",
    "price-asc",
    "price-desc",
    "rating-desc",
    "discount-desc",
    "featured",
  ];

  return {
    q: searchParams.get("q") ?? "",
    category: overrides?.category ?? searchParams.get("category") ?? "",
    subcategory: overrides?.subcategory ?? searchParams.get("sub") ?? "",
    collection: searchParams.get("collection") ?? "",
    minPrice: parseOptionalNumber(searchParams.get("minPrice")),
    maxPrice: parseOptionalNumber(searchParams.get("maxPrice")),
    brands: splitList(searchParams.get("brands")),
    minRating: parseOptionalNumber(searchParams.get("rating")),
    colors: splitList(searchParams.get("colors")),
    sizes: splitList(searchParams.get("sizes")),
    inStockOnly: searchParams.get("inStock") === "1",
    minDiscount: parseOptionalNumber(searchParams.get("discount")),
    sort: sortParam && validSorts.includes(sortParam) ? sortParam : "popularity",
  };
}

export function buildCatalogQueryString(
  state: CatalogFilterState,
  options?: { omitCategory?: boolean; omitSubcategory?: boolean }
): string {
  const params = new URLSearchParams();

  if (state.q.trim()) params.set("q", state.q.trim());
  if (!options?.omitCategory && state.category) {
    params.set("category", state.category);
  }
  if (!options?.omitSubcategory && state.subcategory) {
    params.set("sub", state.subcategory);
  }
  if (state.collection) params.set("collection", state.collection);
  if (typeof state.minPrice === "number") {
    params.set("minPrice", String(state.minPrice));
  }
  if (typeof state.maxPrice === "number") {
    params.set("maxPrice", String(state.maxPrice));
  }
  if (state.brands.length > 0) params.set("brands", state.brands.join(","));
  if (typeof state.minRating === "number") {
    params.set("rating", String(state.minRating));
  }
  if (state.colors.length > 0) params.set("colors", state.colors.join(","));
  if (state.sizes.length > 0) params.set("sizes", state.sizes.join(","));
  if (state.inStockOnly) params.set("inStock", "1");
  if (typeof state.minDiscount === "number") {
    params.set("discount", String(state.minDiscount));
  }
  if (state.sort && state.sort !== "popularity") {
    params.set("sort", state.sort);
  }

  return params.toString();
}

export function extractCatalogFacets(products: Product[]): CatalogFilterFacets {
  const brandSet = new Set<string>();
  const colorMap = new Map<string, string | undefined>();
  const sizeSet = new Set<string>();
  let minPrice = Infinity;
  let maxPrice = 0;

  for (const product of products) {
    brandSet.add(product.brand);
    if (product.price < minPrice) minPrice = product.price;
    if (product.price > maxPrice) maxPrice = product.price;

    for (const variant of product.variants) {
      if (variant.color) {
        if (!colorMap.has(variant.color)) {
          colorMap.set(variant.color, variant.colorHex);
        }
      }
      if (variant.size) {
        sizeSet.add(variant.size);
      }
    }
  }

  return {
    brands: Array.from(brandSet).sort((a, b) => a.localeCompare(b)),
    colors: Array.from(colorMap.entries())
      .map(([name, hex]) => ({ name, hex }))
      .sort((a, b) => a.name.localeCompare(b.name)),
    sizes: Array.from(sizeSet),
    minAvailablePrice: Number.isFinite(minPrice) ? minPrice : 0,
    maxAvailablePrice: maxPrice,
  };
}

export function applyCatalogFiltersAndSort(
  products: Product[],
  state: CatalogFilterState
): Product[] {
  const normalizedQuery = state.q.trim().toLowerCase();

  const filtered = products.filter((product) => {
    if (state.category && product.categorySlug !== state.category) return false;
    if (state.subcategory && product.subcategorySlug !== state.subcategory) {
      return false;
    }
    if (
      state.collection &&
      !product.collections.some((c) => c === state.collection)
    ) {
      return false;
    }
    if (normalizedQuery) {
      const haystack = [
        product.name,
        product.brand,
        product.categoryName,
        product.subcategoryName,
        product.shortDescription,
      ]
        .join(" ")
        .toLowerCase();
      if (!haystack.includes(normalizedQuery)) return false;
    }
    if (typeof state.minPrice === "number" && product.price < state.minPrice) {
      return false;
    }
    if (typeof state.maxPrice === "number" && product.price > state.maxPrice) {
      return false;
    }
    if (
      state.brands.length > 0 &&
      !state.brands.includes(product.brand)
    ) {
      return false;
    }
    if (
      typeof state.minRating === "number" &&
      product.rating < state.minRating
    ) {
      return false;
    }
    if (state.colors.length > 0) {
      const matchesColor = product.variants.some((v) =>
        state.colors.includes(v.color)
      );
      if (!matchesColor) return false;
    }
    if (state.sizes.length > 0) {
      const matchesSize = product.variants.some((v) =>
        state.sizes.includes(v.size)
      );
      if (!matchesSize) return false;
    }
    if (state.inStockOnly && !product.inStock) {
      return false;
    }
    if (typeof state.minDiscount === "number") {
      const discount = calculateDiscountPercent(
        product.price,
        product.originalPrice
      );
      if (discount < state.minDiscount) return false;
    }

    return true;
  });

  const sorted = [...filtered];
  switch (state.sort) {
    case "newest":
      sorted.sort((a, b) => {
        const aNew = a.collections.includes("new-arrivals") ? 1 : 0;
        const bNew = b.collections.includes("new-arrivals") ? 1 : 0;
        return bNew - aNew || b.rating - a.rating;
      });
      break;
    case "price-asc":
      sorted.sort((a, b) => a.price - b.price);
      break;
    case "price-desc":
      sorted.sort((a, b) => b.price - a.price);
      break;
    case "rating-desc":
      sorted.sort(
        (a, b) => b.rating - a.rating || b.reviewCount - a.reviewCount
      );
      break;
    case "discount-desc":
      sorted.sort(
        (a, b) =>
          calculateDiscountPercent(b.price, b.originalPrice) -
          calculateDiscountPercent(a.price, a.originalPrice)
      );
      break;
    case "popularity":
    case "featured":
    default:
      sorted.sort((a, b) => {
        const aTrend = a.isTrending ? 1 : 0;
        const bTrend = b.isTrending ? 1 : 0;
        return bTrend - aTrend || b.reviewCount - a.reviewCount;
      });
      break;
  }

  return sorted;
}
