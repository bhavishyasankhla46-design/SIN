import type {
  Category,
  CategorySlug,
  CollectionKey,
  Product,
  Review,
  Subcategory,
} from "@/types";

export type ProductSortOption =
  | "popularity"
  | "newest"
  | "featured"
  | "price-asc"
  | "price-desc"
  | "rating-desc"
  | "discount-desc";

export interface ProductQueryOptions {
  categorySlug?: CategorySlug | string;
  subcategorySlug?: string;
  collection?: CollectionKey | string;
  search?: string;
  sort?: ProductSortOption;
  page?: number;
  limit?: number;
  trendingOnly?: boolean;
}

export interface PaginatedProductsResult {
  items: Product[];
  total: number;
  page: number;
  limit: number;
  totalPages: number;
  hasMore: boolean;
}

export interface CatalogRepository {
  getCategories(): Promise<Category[]>;
  getCategoryBySlug(slug: string): Promise<Category | null>;
  getSubcategoryBySlug(
    categorySlug: string,
    subcategorySlug: string
  ): Promise<Subcategory | null>;
  getProducts(options?: ProductQueryOptions): Promise<PaginatedProductsResult>;
  getAllProducts(): Promise<Product[]>;
  getProductBySlug(slug: string): Promise<Product | null>;
  getRelatedProducts(product: Product, limit?: number): Promise<Product[]>;
  getReviewsByProductId(productId: string): Promise<Review[]>;
  getFeaturedReviews(limit?: number): Promise<Review[]>;
}
