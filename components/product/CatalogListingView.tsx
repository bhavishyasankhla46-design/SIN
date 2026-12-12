"use client";

import * as React from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { PackageSearch, SlidersHorizontal, X } from "lucide-react";
import {
  Badge,
  Breadcrumbs,
  Button,
  Select,
  Skeleton,
  SkeletonProductCard,
} from "@/components/ui";
import {
  applyCatalogFiltersAndSort,
  buildCatalogQueryString,
  extractCatalogFacets,
  parseCatalogSearchParams,
  SORT_OPTIONS,
  type CatalogFilterState,
} from "@/lib/catalog/filters";
import { formatINR } from "@/lib/format";
import type { ProductSortOption } from "@/lib/repositories";
import { cn } from "@/lib/utils";
import type { BreadcrumbItem, Category, Product, Subcategory } from "@/types";
import { CatalogFilterPanel } from "./CatalogFilterPanel";
import { ProductCard } from "./ProductCard";

export interface CatalogListingViewProps {
  breadcrumbs: BreadcrumbItem[];
  eyebrow?: string;
  title: string;
  description?: string;
  products: Product[];
  categories?: Category[];
  subcategories?: Subcategory[];
  lockedCategorySlug?: string;
  lockedSubcategorySlug?: string;
  basePath?: string;
  emptyTitle?: string;
  emptyDescription?: string;
  pageSize?: number;
  isLoading?: boolean;
}

const emptySubscribe = () => () => {};

interface FilterChip {
  key: string;
  label: string;
  onRemove: () => void;
}

export function CatalogListingView(props: CatalogListingViewProps) {
  if (props.isLoading) {
    return <CatalogListingSkeleton />;
  }

  return <CatalogListingInner {...props} />;
}

function CatalogListingInner({
  breadcrumbs,
  eyebrow = "VELZORA Catalog",
  title,
  description,
  products,
  categories,
  subcategories,
  lockedCategorySlug,
  lockedSubcategorySlug,
  basePath,
  emptyTitle = "No matching pieces found",
  emptyDescription = "Try removing one or more filters or explore all curated departments.",
  pageSize = 12,
}: CatalogListingViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const targetBasePath = basePath ?? pathname ?? "/shop";
  const [visibleCount, setVisibleCount] = React.useState(pageSize);
  const [isBottomSheetOpen, setIsBottomSheetOpen] = React.useState(false);

  const isHydrated = React.useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false
  );

  const filterState = React.useMemo(
    () =>
      parseCatalogSearchParams(searchParams, {
        category: lockedCategorySlug,
        subcategory: lockedSubcategorySlug,
      }),
    [searchParams, lockedCategorySlug, lockedSubcategorySlug]
  );

  const facets = React.useMemo(
    () => extractCatalogFacets(products),
    [products]
  );

  const filteredProducts = React.useMemo(
    () => applyCatalogFiltersAndSort(products, filterState),
    [products, filterState]
  );

  const updateUrlFilters = React.useCallback(
    (patch: Partial<CatalogFilterState>) => {
      const next: CatalogFilterState = { ...filterState, ...patch };
      const qs = buildCatalogQueryString(next, {
        omitCategory: Boolean(lockedCategorySlug),
        omitSubcategory: Boolean(lockedSubcategorySlug),
      });
      setVisibleCount(pageSize);
      router.replace(qs ? `${targetBasePath}?${qs}` : targetBasePath, {
        scroll: false,
      });
    },
    [
      filterState,
      lockedCategorySlug,
      lockedSubcategorySlug,
      pageSize,
      router,
      targetBasePath,
    ]
  );

  const resetAllFilters = React.useCallback(() => {
    setVisibleCount(pageSize);
    router.replace(targetBasePath, { scroll: false });
  }, [pageSize, router, targetBasePath]);

  // Body scroll lock & Escape handler for mobile bottom-sheet filters
  React.useEffect(() => {
    if (!isBottomSheetOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setIsBottomSheetOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isBottomSheetOpen]);

  // Removable chips for active filters
  const activeChips: FilterChip[] = [];
  if (filterState.q.trim()) {
    activeChips.push({
      key: "q",
      label: `Search: “${filterState.q.trim()}”`,
      onRemove: () => updateUrlFilters({ q: "" }),
    });
  }
  if (!lockedCategorySlug && filterState.category) {
    const catName =
      categories?.find((c) => c.slug === filterState.category)?.name ??
      filterState.category;
    activeChips.push({
      key: "category",
      label: `Category: ${catName}`,
      onRemove: () => updateUrlFilters({ category: "", subcategory: "" }),
    });
  }
  if (filterState.collection) {
    activeChips.push({
      key: "collection",
      label: `Collection: ${filterState.collection.replace(/-/g, " ")}`,
      onRemove: () => updateUrlFilters({ collection: "" }),
    });
  }
  if (
    typeof filterState.minPrice === "number" ||
    typeof filterState.maxPrice === "number"
  ) {
    const minStr =
      typeof filterState.minPrice === "number"
        ? formatINR(filterState.minPrice)
        : "₹0";
    const maxStr =
      typeof filterState.maxPrice === "number"
        ? formatINR(filterState.maxPrice)
        : "Any";
    activeChips.push({
      key: "price",
      label: `Price: ${minStr} – ${maxStr}`,
      onRemove: () =>
        updateUrlFilters({ minPrice: undefined, maxPrice: undefined }),
    });
  }
  for (const brand of filterState.brands) {
    activeChips.push({
      key: `brand-${brand}`,
      label: `Brand: ${brand}`,
      onRemove: () =>
        updateUrlFilters({
          brands: filterState.brands.filter((b) => b !== brand),
        }),
    });
  }
  if (typeof filterState.minRating === "number") {
    activeChips.push({
      key: "rating",
      label: `Rating: ${filterState.minRating}★+`,
      onRemove: () => updateUrlFilters({ minRating: undefined }),
    });
  }
  if (typeof filterState.minDiscount === "number") {
    activeChips.push({
      key: "discount",
      label: `Discount: ${filterState.minDiscount}%+`,
      onRemove: () => updateUrlFilters({ minDiscount: undefined }),
    });
  }
  for (const color of filterState.colors) {
    activeChips.push({
      key: `color-${color}`,
      label: `Color: ${color}`,
      onRemove: () =>
        updateUrlFilters({
          colors: filterState.colors.filter((c) => c !== color),
        }),
    });
  }
  for (const size of filterState.sizes) {
    activeChips.push({
      key: `size-${size}`,
      label: `Size: ${size}`,
      onRemove: () =>
        updateUrlFilters({
          sizes: filterState.sizes.filter((s) => s !== size),
        }),
    });
  }
  if (filterState.inStockOnly) {
    activeChips.push({
      key: "inStock",
      label: "In Stock Only",
      onRemove: () => updateUrlFilters({ inStockOnly: false }),
    });
  }

  const visibleProducts = filteredProducts.slice(0, visibleCount);
  const total = filteredProducts.length;
  const remaining = Math.max(0, total - visibleProducts.length);
  const hasMore = remaining > 0;

  return (
    <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Breadcrumbs items={breadcrumbs} />

      {/* Editorial Heading & Controls */}
      <div className="mt-6 flex flex-col gap-5 border-b border-beige pb-6 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-2xl">
          <div className="flex flex-wrap items-center gap-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              {eyebrow}
            </p>
            <Badge variant="demo" size="sm">
              Demo Catalog
            </Badge>
          </div>
          <h1 className="mt-1.5 font-display text-3xl font-medium tracking-tight text-charcoal sm:text-5xl">
            {title}
          </h1>
          {description && (
            <p className="mt-2.5 text-sm leading-relaxed text-muted-brown sm:text-base">
              {description}
            </p>
          )}
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between lg:justify-end">
          <p className="text-xs uppercase tracking-[0.12em] text-muted-brown tabular-nums whitespace-nowrap">
            Showing {visibleProducts.length} of {total}{" "}
            {total === 1 ? "demo item" : "demo items"}
          </p>

          <div className="flex items-center gap-2.5">
            <Button
              type="button"
              variant="secondary"
              size="md"
              onClick={() => setIsBottomSheetOpen(true)}
              leftIcon={<SlidersHorizontal className="h-3.5 w-3.5" />}
              className="lg:hidden shrink-0"
            >
              Filters
              {activeChips.length > 0 ? ` (${activeChips.length})` : ""}
            </Button>

            <div className="flex-1 sm:w-56 sm:flex-none">
              <Select
                aria-label="Sort products"
                value={filterState.sort}
                onChange={(event) =>
                  updateUrlFilters({
                    sort: event.target.value as ProductSortOption,
                  })
                }
                options={SORT_OPTIONS}
              />
            </div>
          </div>
        </div>
      </div>

      {/* Subcategory Chips (when inside a Category) */}
      {subcategories && subcategories.length > 0 && lockedCategorySlug && (
        <div
          aria-label="Subcategories"
          className="mt-6 flex flex-wrap items-center gap-2"
        >
          <Link
            href={`/category/${lockedCategorySlug}`}
            className={cn(
              "rounded-editorial border px-3 py-1.5 text-xs font-medium uppercase tracking-[0.08em] transition-colors whitespace-nowrap",
              !lockedSubcategorySlug
                ? "border-charcoal bg-charcoal text-warm-white"
                : "border-beige bg-pure-white text-charcoal hover:border-muted-brown"
            )}
          >
            All
          </Link>
          {subcategories.map((sub) => (
            <Link
              key={sub.slug}
              href={sub.href}
              className={cn(
                "rounded-editorial border px-3 py-1.5 text-xs font-medium uppercase tracking-[0.08em] transition-colors whitespace-nowrap",
                lockedSubcategorySlug === sub.slug
                  ? "border-charcoal bg-charcoal text-warm-white"
                  : "border-beige bg-pure-white text-charcoal hover:border-muted-brown"
              )}
            >
              {sub.name}
            </Link>
          ))}
        </div>
      )}

      {/* Selected Removable Filter Chips */}
      {activeChips.length > 0 && (
        <div
          aria-label="Active filters"
          className="mt-5 flex flex-wrap items-center gap-2"
        >
          {activeChips.map((chip) => (
            <button
              key={chip.key}
              type="button"
              onClick={chip.onRemove}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-pill border border-beige bg-pure-white px-3 py-1 text-xs text-charcoal transition-colors hover:border-charcoal"
            >
              <span>{chip.label}</span>
              <X className="h-3 w-3 text-muted-brown" aria-hidden="true" />
            </button>
          ))}
          <button
            type="button"
            onClick={resetAllFilters}
            className="cursor-pointer px-2 py-1 text-xs font-medium uppercase tracking-[0.08em] text-muted-brown underline-offset-4 hover:text-charcoal hover:underline"
          >
            Clear All
          </button>
        </div>
      )}

      {/* Main Grid + Desktop Sidebar */}
      <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
        {/* Desktop Filter Sidebar */}
        <aside
          aria-label="Product filters"
          className="hidden lg:col-span-3 lg:block sticky top-24 rounded-card border border-beige bg-pure-white p-5"
        >
          <div className="mb-4 flex items-center justify-between border-b border-beige pb-3">
            <span className="text-xs font-semibold uppercase tracking-[0.14em] text-charcoal">
              Filters
            </span>
            {activeChips.length > 0 && (
              <Badge variant="beige" size="sm">
                {activeChips.length} active
              </Badge>
            )}
          </div>
          <CatalogFilterPanel
            state={filterState}
            facets={facets}
            categories={categories}
            lockedCategorySlug={lockedCategorySlug}
            onUpdate={updateUrlFilters}
            onResetAll={resetAllFilters}
          />
        </aside>

        {/* Product Results Column */}
        <div className="lg:col-span-9">
          {total === 0 ? (
            <div className="flex flex-col items-center justify-center gap-4 rounded-card border border-beige bg-pure-white px-6 py-16 text-center">
              <div className="flex h-14 w-14 items-center justify-center rounded-full border border-beige bg-warm-white text-muted-brown">
                <PackageSearch className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="flex flex-col gap-1">
                <h2 className="font-display text-2xl text-charcoal">
                  {emptyTitle}
                </h2>
                <p className="max-w-md text-sm text-muted-brown">
                  {emptyDescription}
                </p>
              </div>
              <div className="flex flex-wrap items-center justify-center gap-3">
                {activeChips.length > 0 && (
                  <Button variant="secondary" onClick={resetAllFilters}>
                    Clear Active Filters
                  </Button>
                )}
                <Button variant="primary" onClick={() => router.push("/shop")}>
                  Browse Shop All
                </Button>
              </div>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {visibleProducts.map((product, index) => (
                  <ProductCard
                    key={product.id}
                    product={product}
                    priority={index < 3}
                  />
                ))}
              </div>

              <div className="mt-12 flex flex-col items-center gap-4 border-t border-beige pt-8">
                <p className="text-xs uppercase tracking-[0.12em] text-muted-brown tabular-nums">
                  Viewed {visibleProducts.length} of {total} items
                </p>

                {hasMore && (
                  <Button
                    variant="secondary"
                    size="lg"
                    onClick={() => setVisibleCount((prev) => prev + pageSize)}
                  >
                    Load More ({Math.min(pageSize, remaining)} of {remaining}{" "}
                    remaining)
                  </Button>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Mobile Bottom-Sheet Filter Drawer */}
      {isBottomSheetOpen &&
        isHydrated &&
        createPortal(
          <div
            className="fixed inset-0 z-50 flex items-end lg:hidden"
            role="dialog"
            aria-modal="true"
            aria-label="Filter products"
          >
            <div
              className="fixed inset-0 bg-charcoal/55 backdrop-blur-[2px]"
              onClick={() => setIsBottomSheetOpen(false)}
              aria-hidden="true"
            />
            <div className="relative z-10 flex max-h-[85vh] w-full flex-col rounded-t-2xl border-t border-beige bg-pure-white shadow-drawer">
              <div className="flex items-center justify-between border-b border-beige px-5 py-4">
                <div className="flex items-center gap-2">
                  <h2 className="font-display text-2xl font-medium text-charcoal">
                    Filters
                  </h2>
                  {activeChips.length > 0 && (
                    <Badge variant="beige" size="sm">
                      {activeChips.length}
                    </Badge>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setIsBottomSheetOpen(false)}
                  aria-label="Close filters"
                  className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-editorial text-muted-brown hover:bg-beige/40 hover:text-charcoal"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto px-5 py-4">
                <CatalogFilterPanel
                  state={filterState}
                  facets={facets}
                  categories={categories}
                  lockedCategorySlug={lockedCategorySlug}
                  onUpdate={updateUrlFilters}
                  onResetAll={resetAllFilters}
                />
              </div>

              <div className="grid grid-cols-2 gap-3 border-t border-beige bg-warm-white px-5 py-4">
                <Button variant="secondary" onClick={resetAllFilters}>
                  Reset All
                </Button>
                <Button
                  variant="primary"
                  onClick={() => setIsBottomSheetOpen(false)}
                >
                  Show {total} {total === 1 ? "Item" : "Items"}
                </Button>
              </div>
            </div>
          </div>,
          document.body
        )}
    </main>
  );
}

export function CatalogListingSkeleton() {
  return (
    <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Skeleton className="h-4 w-48" />
      <div className="mt-6 flex flex-col gap-4 border-b border-beige pb-6 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex flex-col gap-2">
          <Skeleton className="h-3.5 w-32" />
          <Skeleton className="h-10 w-64" />
        </div>
        <Skeleton className="h-11 w-48" />
      </div>
      <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12">
        <div className="hidden lg:col-span-3 lg:block">
          <Skeleton className="h-96 w-full" rounded="card" />
        </div>
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3 lg:col-span-9">
          {Array.from({ length: 6 }, (_, i) => (
            <SkeletonProductCard key={i} />
          ))}
        </div>
      </div>
    </main>
  );
}
