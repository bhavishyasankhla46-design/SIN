import { SupabaseCatalogRepository } from "./supabaseCatalogRepository";
import type { CatalogRepository, ProductQueryOptions } from "./types";
import type { Product } from "@/types";

export type {
  CatalogRepository,
  PaginatedProductsResult,
  ProductQueryOptions,
  ProductSortOption,
} from "./types";

/**
 * Active catalog repository backed by Supabase Postgres.
 * Throws SupabaseConfigError cleanly when env vars are missing or unreachable.
 */
export const catalogRepository: CatalogRepository =
  new SupabaseCatalogRepository();

export async function getCategories() {
  return catalogRepository.getCategories();
}

export async function getCategoryBySlug(slug: string) {
  return catalogRepository.getCategoryBySlug(slug);
}

export async function getSubcategoryBySlug(
  categorySlug: string,
  subcategorySlug: string
) {
  return catalogRepository.getSubcategoryBySlug(categorySlug, subcategorySlug);
}

export async function getProducts(options?: ProductQueryOptions) {
  return catalogRepository.getProducts(options);
}

export async function getAllProducts() {
  return catalogRepository.getAllProducts();
}

export async function getProductBySlug(slug: string) {
  return catalogRepository.getProductBySlug(slug);
}

export async function getRelatedProducts(product: Product, limit = 4) {
  return catalogRepository.getRelatedProducts(product, limit);
}

export async function getReviewsByProductId(productId: string) {
  return catalogRepository.getReviewsByProductId(productId);
}

export async function getFeaturedReviews(limit = 3) {
  return catalogRepository.getFeaturedReviews(limit);
}
