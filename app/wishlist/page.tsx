"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, Heart, ShoppingBag, Sparkles, Trash2 } from "lucide-react";
import { useStorefront } from "@/components/layout/StorefrontProvider";
import {
  CatalogUnavailableState,
  ProductCard,
} from "@/components/product";
import { Badge, Breadcrumbs, Button, SkeletonProductCard } from "@/components/ui";
import type { Product } from "@/types";

interface DbErrorState {
  message: string;
  missingVars?: string[];
}

export default function WishlistPage() {
  const {
    wishlistIds,
    wishlistProducts: accountWishlistProducts,
    isAuthenticated,
    dbConfigured,
    isSyncingWishlist,
    toggleWishlist,
    moveWishlistToCart,
  } = useStorefront();

  const [guestFetchResult, setGuestFetchResult] = React.useState<{
    idsKey: string;
    products: Product[];
    dbError: DbErrorState | null;
  }>({
    idsKey: "",
    products: [],
    dbError: null,
  });

  const idsKey = wishlistIds.join(",");
  const useAccountSource = isAuthenticated && dbConfigured;

  React.useEffect(() => {
    if (useAccountSource || !idsKey) return;

    const controller = new AbortController();

    async function loadGuestProducts() {
      try {
        const res = await fetch(
          `/api/catalog/by-ids?ids=${encodeURIComponent(idsKey)}`,
          { signal: controller.signal }
        );
        const data = (await res.json()) as {
          configured?: boolean;
          error?: string;
          missingVars?: string[];
          products?: Product[];
        };

        if (controller.signal.aborted) return;

        if (!res.ok || data.configured === false) {
          setGuestFetchResult({
            idsKey,
            products: [],
            dbError: {
              message:
                data.error ??
                "Supabase is not configured or the catalog could not be queried.",
              missingVars: data.missingVars,
            },
          });
        } else {
          setGuestFetchResult({
            idsKey,
            products: data.products ?? [],
            dbError: null,
          });
        }
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          setGuestFetchResult({
            idsKey,
            products: [],
            dbError: { message: "Unable to load saved wishlist items." },
          });
        }
      }
    }

    loadGuestProducts();

    return () => {
      controller.abort();
    };
  }, [useAccountSource, idsKey]);

  const idSet = React.useMemo(() => new Set(wishlistIds), [wishlistIds]);

  const isGuestLoading =
    !useAccountSource && Boolean(idsKey) && guestFetchResult.idsKey !== idsKey;

  const isLoading = isSyncingWishlist && accountWishlistProducts.length === 0 && useAccountSource
    ? true
    : isGuestLoading;

  const dbError = !useAccountSource ? guestFetchResult.dbError : null;

  const visibleProducts = React.useMemo(() => {
    const source = useAccountSource
      ? accountWishlistProducts
      : guestFetchResult.products;
    return source.filter((p) => idSet.has(p.id));
  }, [useAccountSource, accountWishlistProducts, guestFetchResult.products, idSet]);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Wishlist" },
        ]}
      />

      <div className="mt-4 flex flex-wrap items-end justify-between gap-4 border-b border-beige pb-6">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              Saved Items
            </p>
            <Badge
              variant={useAccountSource ? "success" : "demo"}
              size="sm"
            >
              {useAccountSource
                ? "Synced to Account"
                : "Guest Wishlist · Local"}
            </Badge>
          </div>
          <h1 className="mt-1 font-display text-4xl font-medium tracking-tight text-charcoal sm:text-5xl">
            Your Wishlist
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-brown">
            Save favourite pieces to revisit or move straight to your shopping
            bag.{" "}
            {useAccountSource
              ? "Your saved items stay synced with your account."
              : "Sign in anytime to save your wishlist permanently across devices."}
          </p>
        </div>

        <Link
          href="/cart"
          className="inline-flex items-center gap-1.5 rounded-editorial border border-beige bg-pure-white px-4 py-2 text-xs font-medium uppercase tracking-[0.1em] text-charcoal transition-colors hover:border-charcoal"
        >
          <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
          View Bag
        </Link>
      </div>

      {!isAuthenticated && wishlistIds.length > 0 && dbConfigured && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-card border border-beige bg-pure-white px-5 py-3.5">
          <div className="flex items-center gap-2.5 text-sm text-charcoal">
            <Sparkles
              className="h-4 w-4 shrink-0 text-muted-brown"
              aria-hidden="true"
            />
            <span>
              Sign in to sync these {wishlistIds.length} saved{" "}
              {wishlistIds.length === 1 ? "item" : "items"} permanently to your
              VELZORA account.
            </span>
          </div>
          <Link
            href="/auth/login?next=/wishlist"
            className="inline-flex items-center gap-1 text-xs font-medium uppercase tracking-[0.12em] text-charcoal underline underline-offset-4 hover:text-muted-brown"
          >
            Sign In & Sync
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      )}

      {!useAccountSource && idsKey && dbError ? (
        <CatalogUnavailableState
          message={dbError.message}
          missingVars={dbError.missingVars}
        />
      ) : isLoading ? (
        <div className="mt-8 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
          <SkeletonProductCard />
          <SkeletonProductCard />
          <SkeletonProductCard />
          <SkeletonProductCard />
        </div>
      ) : visibleProducts.length === 0 ? (
        <div className="my-12 flex flex-col items-center justify-center gap-4 rounded-card border border-beige bg-pure-white px-6 py-16 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-full border border-beige bg-warm-white text-muted-brown">
            <Heart className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="font-display text-2xl font-medium text-charcoal">
            No saved items yet
          </h2>
          <p className="max-w-md text-sm text-muted-brown">
            Tap the heart icon on any product across our curated catalogue to
            save it here for later.
          </p>
          <div className="mt-2 flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/shop"
              className="inline-flex h-11 items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.12em] text-warm-white transition-colors hover:bg-charcoal/90"
            >
              Explore Shop All
            </Link>
            <Link
              href="/cart"
              className="inline-flex h-11 items-center justify-center rounded-editorial border border-beige bg-transparent px-6 text-xs font-medium uppercase tracking-[0.12em] text-charcoal transition-colors hover:bg-beige/40"
            >
              View Shopping Bag
            </Link>
          </div>
        </div>
      ) : (
        <div className="mt-8 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {visibleProducts.map((product) => (
            <div key={product.id} className="flex flex-col gap-2.5">
              <ProductCard product={product} />
              <div className="grid grid-cols-[1fr_auto] gap-2">
                <Button
                  variant="primary"
                  size="sm"
                  disabled={!product.inStock || isSyncingWishlist}
                  onClick={() => void moveWishlistToCart(product)}
                >
                  <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
                  {product.inStock ? "Move to Bag" : "Out of Stock"}
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  aria-label={`Remove ${product.name} from wishlist`}
                  disabled={isSyncingWishlist}
                  onClick={() => toggleWishlist(product)}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
