import { DEMO_CATEGORIES, DEMO_PRODUCTS, DEMO_REVIEWS } from "@/data/catalog";
import { calculateDiscountPercent } from "@/lib/format";
import type { Category, CollectionKey, Product, Review, Subcategory } from "@/types";
import type {
  CatalogRepository,
  PaginatedProductsResult,
  ProductQueryOptions,
} from "./types";

const DEFAULT_PAGE_SIZE = 12;

export class SeedCatalogRepository implements CatalogRepository {
  async getCategories(): Promise<Category[]> {
    return DEMO_CATEGORIES;
  }

  async getCategoryBySlug(slug: string): Promise<Category | null> {
    return DEMO_CATEGORIES.find((cat) => cat.slug === slug) ?? null;
  }

  async getSubcategoryBySlug(
    categorySlug: string,
    subcategorySlug: string
  ): Promise<Subcategory | null> {
    const category = await this.getCategoryBySlug(categorySlug);
    if (!category) return null;
    return (
      category.subcategories.find((sub) => sub.slug === subcategorySlug) ?? null
    );
  }

  async getAllProducts(): Promise<Product[]> {
    return DEMO_PRODUCTS;
  }

  async getProducts(
    options: ProductQueryOptions = {}
  ): Promise<PaginatedProductsResult> {
    const {
      categorySlug,
      subcategorySlug,
      collection,
      search,
      sort = "featured",
      page = 1,
      limit = DEFAULT_PAGE_SIZE,
      trendingOnly = false,
    } = options;

    const normalizedSearch = search?.trim().toLowerCase() ?? "";

    const filtered = DEMO_PRODUCTS.filter((product) => {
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
      sorted.sort((a, b) => b.rating - a.rating || b.reviewCount - a.reviewCount);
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
    } else if (sort === "popularity") {
      sorted.sort((a, b) => b.reviewCount - a.reviewCount);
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
    return DEMO_PRODUCTS.find((product) => product.slug === slug) ?? null;
  }

  async getRelatedProducts(product: Product, limit = 4): Promise<Product[]> {
    const sameCategory = DEMO_PRODUCTS.filter(
      (item) =>
        item.id !== product.id && item.categorySlug === product.categorySlug
    );
    return sameCategory.slice(0, limit);
  }

  async getReviewsByProductId(productId: string): Promise<Review[]> {
    const direct = DEMO_REVIEWS.filter((r) => r.productId === productId);
    return direct.length > 0 ? direct : DEMO_REVIEWS.slice(0, 2);
  }

  async getFeaturedReviews(limit = 3): Promise<Review[]> {
    return DEMO_REVIEWS.slice(0, limit);
  }
}
