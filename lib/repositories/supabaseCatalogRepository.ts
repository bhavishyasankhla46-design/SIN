import "server-only";

import { calculateDiscountPercent } from "@/lib/format";
import { SupabaseConfigError } from "@/lib/supabase/env";
import { createSupabasePublicServerClient } from "@/lib/supabase/server";
import type {
  Category,
  CategorySlug,
  CollectionKey,
  Product,
  ProductImage,
  ProductSpecification,
  ProductVariant,
  Review,
  Subcategory,
} from "@/types";
import type {
  CatalogRepository,
  PaginatedProductsResult,
  ProductQueryOptions,
} from "./types";

interface DbCategoryRow {
  id: string;
  parent_id: string | null;
  slug: string;
  name: string;
  subtitle: string | null;
  description: string | null;
  image_url: string | null;
  image_alt: string | null;
  sort_order: number;
}

interface DbProductImageRow {
  url: string;
  alt_text: string;
  width: number | null;
  height: number | null;
  sort_order: number;
}

interface DbInventoryRow {
  quantity: number;
}

interface DbProductVariantRow {
  id: string;
  sku: string;
  size: string;
  color: string;
  color_hex: string | null;
  is_active: boolean;
  inventory: DbInventoryRow | DbInventoryRow[] | null;
}

interface DbProductRow {
  id: string;
  slug: string;
  name: string;
  brand: string;
  category_id: string;
  subcategory_id: string | null;
  short_description: string;
  description: string;
  price: number | string;
  original_price: number | string | null;
  badge: string | null;
  collections: string[] | null;
  specifications: ProductSpecification[] | null;
  rating_avg: number | string;
  review_count: number;
  is_trending: boolean;
  is_demo: boolean;
  product_images: DbProductImageRow[] | null;
  product_variants: DbProductVariantRow[] | null;
}

interface DbReviewRow {
  id: string;
  product_id: string;
  author_name: string;
  city: string;
  rating: number | string;
  title: string | null;
  comment: string;
  is_demo: boolean;
  products?: { name?: string } | { name?: string }[] | null;
}

const DEFAULT_PAGE_SIZE = 12;

export class SupabaseCatalogRepository implements CatalogRepository {
  private getClient() {
    return createSupabasePublicServerClient();
  }

  async getCategories(): Promise<Category[]> {
    const supabase = this.getClient();
    const { data, error } = await supabase
      .from("categories")
      .select(
        "id, parent_id, slug, name, subtitle, description, image_url, image_alt, sort_order"
      )
      .eq("is_active", true)
      .order("sort_order", { ascending: true });

    if (error) {
      throw new SupabaseConfigError(
        "SUPABASE_QUERY_FAILED",
        `Failed to load categories from Supabase: ${error.message}`
      );
    }

    const rows = (data ?? []) as DbCategoryRow[];
    const parents = rows.filter((r) => r.parent_id === null);
    const childrenByParent = new Map<string, DbCategoryRow[]>();

    for (const row of rows) {
      if (row.parent_id) {
        const list = childrenByParent.get(row.parent_id) ?? [];
        list.push(row);
        childrenByParent.set(row.parent_id, list);
      }
    }

    return parents.map((parent) => {
      const catSlug = parent.slug as CategorySlug;
      const subs: Subcategory[] = (childrenByParent.get(parent.id) ?? []).map(
        (sub) => ({
          id: sub.id,
          slug: sub.slug,
          name: sub.name,
          categorySlug: catSlug,
          description: sub.description ?? "",
          href: `/category/${catSlug}/${sub.slug}`,
        })
      );

      return {
        id: parent.id,
        slug: catSlug,
        name: parent.name,
        subtitle: parent.subtitle ?? "",
        description: parent.description ?? "",
        image: parent.image_url ?? "/images/editorial/hero.jpg",
        imageAlt: parent.image_alt ?? parent.name,
        href: `/category/${catSlug}`,
        subcategories: subs,
        isDemo: true,
      };
    });
  }

  async getCategoryBySlug(slug: string): Promise<Category | null> {
    const categories = await this.getCategories();
    return categories.find((c) => c.slug === slug) ?? null;
  }

  async getSubcategoryBySlug(
    categorySlug: string,
    subcategorySlug: string
  ): Promise<Subcategory | null> {
    const category = await this.getCategoryBySlug(categorySlug);
    if (!category) return null;
    return (
      category.subcategories.find((s) => s.slug === subcategorySlug) ?? null
    );
  }

  private mapProductRow(
    row: DbProductRow,
    categoryById: Map<string, DbCategoryRow>
  ): Product {
    const cat = categoryById.get(row.category_id);
    const sub = row.subcategory_id
      ? categoryById.get(row.subcategory_id)
      : undefined;

    const sortedImages: ProductImage[] = [...(row.product_images ?? [])]
      .sort((a, b) => a.sort_order - b.sort_order)
      .map((img) => ({
        url: img.url,
        alt: img.alt_text,
        width: img.width ?? 600,
        height: img.height ?? 800,
      }));

    const variants: ProductVariant[] = (row.product_variants ?? [])
      .filter((v) => v.is_active)
      .map((v) => {
        const inv = Array.isArray(v.inventory) ? v.inventory[0] : v.inventory;
        return {
          id: v.id,
          sku: v.sku,
          size: v.size,
          color: v.color,
          colorHex: v.color_hex ?? undefined,
          stock: inv?.quantity ?? 0,
        };
      });

    const totalStock = variants.reduce((sum, v) => sum + v.stock, 0);
    const primaryImg = sortedImages[0] ?? {
      url: cat?.image_url ?? "/images/editorial/hero.jpg",
      alt: row.name,
    };

    return {
      id: row.id,
      slug: row.slug,
      name: row.name,
      brand: row.brand,
      categorySlug: (cat?.slug ?? "fashion") as CategorySlug,
      categoryName: cat?.name ?? "Catalog",
      subcategorySlug: sub?.slug ?? "",
      subcategoryName: sub?.name ?? "",
      price: Number(row.price),
      originalPrice:
        row.original_price !== null ? Number(row.original_price) : null,
      rating: Number(row.rating_avg),
      reviewCount: row.review_count,
      images: sortedImages.length > 0 ? sortedImages : [primaryImg],
      image: primaryImg.url,
      imageAlt: primaryImg.alt,
      shortDescription: row.short_description,
      description: row.description,
      specifications: Array.isArray(row.specifications)
        ? row.specifications
        : [],
      variants,
      stock: totalStock,
      inStock: totalStock > 0,
      badge: row.badge ?? undefined,
      collections: (row.collections ?? []) as CollectionKey[],
      isTrending: row.is_trending,
      isDemo: true,
    };
  }

  private async fetchAllProductsAndCategories(): Promise<{
    products: Product[];
    categoryById: Map<string, DbCategoryRow>;
  }> {
    const supabase = this.getClient();

    const [catRes, prodRes] = await Promise.all([
      supabase
        .from("categories")
        .select(
          "id, parent_id, slug, name, subtitle, description, image_url, image_alt, sort_order"
        )
        .eq("is_active", true),
      supabase
        .from("products")
        .select(
          `
          id, slug, name, brand, category_id, subcategory_id,
          short_description, description, price, original_price,
          badge, collections, specifications, rating_avg, review_count,
          is_trending, is_demo,
          product_images ( url, alt_text, width, height, sort_order ),
          product_variants (
            id, sku, size, color, color_hex, is_active,
            inventory ( quantity )
          )
        `
        )
        .eq("is_active", true),
    ]);

    if (catRes.error) {
      throw new SupabaseConfigError(
        "SUPABASE_QUERY_FAILED",
        `Failed to load categories from Supabase: ${catRes.error.message}`
      );
    }
    if (prodRes.error) {
      throw new SupabaseConfigError(
        "SUPABASE_QUERY_FAILED",
        `Failed to load products from Supabase: ${prodRes.error.message}`
      );
    }

    const catRows = (catRes.data ?? []) as DbCategoryRow[];
    const categoryById = new Map<string, DbCategoryRow>(
      catRows.map((c) => [c.id, c])
    );

    const prodRows = (prodRes.data ?? []) as unknown as DbProductRow[];
    const products = prodRows.map((row) =>
      this.mapProductRow(row, categoryById)
    );

    return { products, categoryById };
  }

  async getAllProducts(): Promise<Product[]> {
    const { products } = await this.fetchAllProductsAndCategories();
    return products;
  }

  async getProducts(
    options: ProductQueryOptions = {}
  ): Promise<PaginatedProductsResult> {
    const {
      categorySlug,
      subcategorySlug,
      collection,
      search,
      sort = "popularity",
      page = 1,
      limit = DEFAULT_PAGE_SIZE,
      trendingOnly = false,
    } = options;

    const allProducts = await this.getAllProducts();
    const normalizedSearch = search?.trim().toLowerCase() ?? "";

    const filtered = allProducts.filter((product) => {
      if (categorySlug && product.categorySlug !== categorySlug) return false;
      if (subcategorySlug && product.subcategorySlug !== subcategorySlug) {
        return false;
      }
      if (
        collection &&
        !product.collections.includes(collection as CollectionKey)
      ) {
        return false;
      }
      if (trendingOnly && !product.isTrending) return false;
      if (normalizedSearch) {
        const haystack = [
          product.name,
          product.brand,
          product.categoryName,
          product.subcategoryName,
          product.shortDescription,
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(normalizedSearch)) return false;
      }
      return true;
    });

    const sorted = [...filtered];
    if (sort === "price-asc") {
      sorted.sort((a, b) => a.price - b.price);
    } else if (sort === "price-desc") {
      sorted.sort((a, b) => b.price - a.price);
    } else if (sort === "rating-desc") {
      sorted.sort(
        (a, b) => b.rating - a.rating || b.reviewCount - a.reviewCount
      );
    } else if (sort === "discount-desc") {
      sorted.sort(
        (a, b) =>
          calculateDiscountPercent(b.price, b.originalPrice) -
          calculateDiscountPercent(a.price, a.originalPrice)
      );
    } else if (sort === "newest") {
      sorted.sort((a, b) => {
        const aNew = a.collections.includes("new-arrivals") ? 1 : 0;
        const bNew = b.collections.includes("new-arrivals") ? 1 : 0;
        return bNew - aNew || b.rating - a.rating;
      });
    } else {
      sorted.sort(
        (a, b) =>
          Number(Boolean(b.isTrending)) - Number(Boolean(a.isTrending)) ||
          b.reviewCount - a.reviewCount
      );
    }

    const safeLimit = Math.max(1, limit);
    const total = sorted.length;
    const totalPages = Math.max(1, Math.ceil(total / safeLimit));
    const safePage = Math.max(1, Math.min(page, totalPages));
    const start = (safePage - 1) * safeLimit;
    const items = sorted.slice(start, start + safeLimit);

    return {
      items,
      total,
      page: safePage,
      limit: safeLimit,
      totalPages,
      hasMore: safePage < totalPages,
    };
  }

  async getProductBySlug(slug: string): Promise<Product | null> {
    const supabase = this.getClient();

    const [catRes, prodRes] = await Promise.all([
      supabase
        .from("categories")
        .select(
          "id, parent_id, slug, name, subtitle, description, image_url, image_alt, sort_order"
        )
        .eq("is_active", true),
      supabase
        .from("products")
        .select(
          `
          id, slug, name, brand, category_id, subcategory_id,
          short_description, description, price, original_price,
          badge, collections, specifications, rating_avg, review_count,
          is_trending, is_demo,
          product_images ( url, alt_text, width, height, sort_order ),
          product_variants (
            id, sku, size, color, color_hex, is_active,
            inventory ( quantity )
          )
        `
        )
        .eq("slug", slug)
        .eq("is_active", true)
        .maybeSingle(),
    ]);

    if (catRes.error) {
      throw new SupabaseConfigError(
        "SUPABASE_QUERY_FAILED",
        `Failed to load categories: ${catRes.error.message}`
      );
    }
    if (prodRes.error) {
      throw new SupabaseConfigError(
        "SUPABASE_QUERY_FAILED",
        `Failed to load product: ${prodRes.error.message}`
      );
    }
    if (!prodRes.data) return null;

    const categoryById = new Map<string, DbCategoryRow>(
      ((catRes.data ?? []) as DbCategoryRow[]).map((c) => [c.id, c])
    );

    return this.mapProductRow(
      prodRes.data as unknown as DbProductRow,
      categoryById
    );
  }

  async getRelatedProducts(product: Product, limit = 4): Promise<Product[]> {
    const { items } = await this.getProducts({
      categorySlug: product.categorySlug,
      limit: limit + 1,
    });
    return items.filter((item) => item.id !== product.id).slice(0, limit);
  }

  async getReviewsByProductId(productId: string): Promise<Review[]> {
    const supabase = this.getClient();
    const { data, error } = await supabase
      .from("reviews")
      .select(
        "id, product_id, author_name, city, rating, title, comment, is_demo, products(name)"
      )
      .eq("product_id", productId)
      .eq("is_approved", true)
      .order("created_at", { ascending: false });

    if (error) {
      throw new SupabaseConfigError(
        "SUPABASE_QUERY_FAILED",
        `Failed to load reviews: ${error.message}`
      );
    }

    return ((data ?? []) as unknown as DbReviewRow[]).map((row) => {
      const prodMeta = Array.isArray(row.products)
        ? row.products[0]
        : row.products;
      return {
        id: row.id,
        productId: row.product_id,
        productName: prodMeta?.name ?? "Product",
        authorName: row.author_name,
        city: row.city,
        rating: Number(row.rating),
        title: row.title ?? undefined,
        comment: row.comment,
        dateLabel: row.is_demo ? "Demo Review · Sample" : "Customer Review",
        isDemo: true,
      };
    });
  }

  async getFeaturedReviews(limit = 3): Promise<Review[]> {
    const supabase = this.getClient();
    const { data, error } = await supabase
      .from("reviews")
      .select(
        "id, product_id, author_name, city, rating, title, comment, is_demo, products(name)"
      )
      .eq("is_approved", true)
      .order("created_at", { ascending: false })
      .limit(limit);

    if (error) {
      throw new SupabaseConfigError(
        "SUPABASE_QUERY_FAILED",
        `Failed to load featured reviews: ${error.message}`
      );
    }

    return ((data ?? []) as unknown as DbReviewRow[]).map((row) => {
      const prodMeta = Array.isArray(row.products)
        ? row.products[0]
        : row.products;
      return {
        id: row.id,
        productId: row.product_id,
        productName: prodMeta?.name ?? "Product",
        authorName: row.author_name,
        city: row.city,
        rating: Number(row.rating),
        title: row.title ?? undefined,
        comment: row.comment,
        dateLabel: row.is_demo ? "Demo Review · Sample" : "Customer Review",
        isDemo: true,
      };
    });
  }
}
