"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Heart,
  ShoppingBag,
  Sparkles,
} from "lucide-react";
import { CartItemRow, CartSummary, CouponForm } from "@/components/cart";
import { useStorefront } from "@/components/layout/StorefrontProvider";
import { Badge, Breadcrumbs, Button, Skeleton } from "@/components/ui";

export default function CartPage() {
  const router = useRouter();
  const {
    quote,
    isSyncingCart,
    isAuthenticated,
    dbConfigured,
    updateCartItemQuantity,
    removeCartItem,
    changeCartVariant,
    clearCart,
    applyCoupon,
    removeCoupon,
  } = useStorefront();

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
      <Breadcrumbs
        items={[
          { label: "Home", href: "/" },
          { label: "Shopping Bag" },
        ]}
      />

      <div className="mt-4 flex flex-wrap items-end justify-between gap-4 border-b border-beige pb-6">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              Shopping Bag
            </p>
            <Badge variant={isAuthenticated ? "success" : "demo"} size="sm">
              {isAuthenticated ? "Synced to Account" : "Guest Bag · Local"}
            </Badge>
          </div>
          <h1 className="mt-1 font-display text-4xl font-medium tracking-tight text-charcoal sm:text-5xl">
            Your Shopping Bag
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-brown">
            Prices, variant stock, shipping thresholds, and coupon eligibility
            are verified directly against the catalog database.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {quote.items.length > 0 && (
            <button
              type="button"
              onClick={() => void clearCart()}
              disabled={isSyncingCart}
              className="cursor-pointer text-xs font-medium uppercase tracking-[0.1em] text-muted-brown underline-offset-4 transition-colors hover:text-charcoal hover:underline disabled:opacity-50"
            >
              Clear Bag
            </button>
          )}
          <Link
            href="/wishlist"
            className="inline-flex items-center gap-1.5 rounded-editorial border border-beige bg-pure-white px-4 py-2 text-xs font-medium uppercase tracking-[0.1em] text-charcoal transition-colors hover:border-charcoal"
          >
            <Heart className="h-3.5 w-3.5" aria-hidden="true" />
            Wishlist
          </Link>
        </div>
      </div>

      {!dbConfigured && (
        <div
          role="alert"
          className="mt-6 flex items-start gap-3 rounded-card border border-warning/40 bg-warning-bg p-4 text-sm text-warning"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div className="flex flex-col gap-1">
            <p className="font-medium">
              Supabase database not configured in <code>.env.local</code>
            </p>
            <p className="text-xs leading-relaxed">
              Showing local guest items and estimated totals only. Server-side
              stock verification, coupon validation, and persistent account cart
              sync require Supabase environment variables.
            </p>
          </div>
        </div>
      )}

      {quote.notices.length > 0 && (
        <div
          role="status"
          className="mt-6 flex items-start gap-3 rounded-card border border-warning/40 bg-warning-bg p-4 text-sm text-warning"
        >
          <AlertTriangle
            className="mt-0.5 h-5 w-5 shrink-0"
            aria-hidden="true"
          />
          <div className="flex flex-col gap-1">
            <p className="font-medium">
              Server verification adjusted items in your bag
            </p>
            <ul className="list-disc space-y-0.5 pl-4 text-xs">
              {quote.notices.map((notice) => (
                <li key={notice}>{notice}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {!isAuthenticated && quote.items.length > 0 && dbConfigured && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-card border border-beige bg-pure-white px-5 py-3.5">
          <div className="flex items-center gap-2.5 text-sm text-charcoal">
            <Sparkles
              className="h-4 w-4 shrink-0 text-muted-brown"
              aria-hidden="true"
            />
            <span>
              Sign in to save your bag across devices — any guest items here
              merge automatically into your account.
            </span>
          </div>
          <Link
            href="/auth/login?next=/cart"
            className="inline-flex items-center gap-1 text-xs font-medium uppercase tracking-[0.12em] text-charcoal underline underline-offset-4 hover:text-muted-brown"
          >
            Sign In & Sync
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      )}

      {isSyncingCart && quote.items.length === 0 ? (
        <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12">
          <div className="flex flex-col gap-4 lg:col-span-8">
            <Skeleton className="h-36 w-full" rounded="card" />
            <Skeleton className="h-36 w-full" rounded="card" />
          </div>
          <div className="lg:col-span-4">
            <Skeleton className="h-80 w-full" rounded="card" />
          </div>
        </div>
      ) : quote.items.length === 0 ? (
        <div className="my-12 flex flex-col items-center justify-center gap-4 rounded-card border border-beige bg-pure-white px-6 py-16 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-full border border-beige bg-warm-white text-muted-brown">
            <ShoppingBag className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="font-display text-2xl font-medium text-charcoal">
            Your shopping bag is empty
          </h2>
          <p className="max-w-md text-sm text-muted-brown">
            Explore our curated seasonal collections across fashion, beauty,
            electronics, and home objects — or check items saved to your
            wishlist.
          </p>
          <div className="mt-2 flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/shop"
              className="inline-flex h-11 items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.12em] text-warm-white transition-colors hover:bg-charcoal/90"
            >
              Explore Shop All
            </Link>
            <Link
              href="/wishlist"
              className="inline-flex h-11 items-center justify-center rounded-editorial border border-beige bg-transparent px-6 text-xs font-medium uppercase tracking-[0.12em] text-charcoal transition-colors hover:bg-beige/40"
            >
              View Wishlist
            </Link>
          </div>
        </div>
      ) : (
        <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12">
          {/* Bag Line Items */}
          <div className="lg:col-span-8">
            <ul className="flex flex-col gap-4">
              {quote.items.map((item) => (
                <CartItemRow
                  key={`${item.productId}::${item.variantId ?? ""}`}
                  item={item}
                  isBusy={isSyncingCart}
                  onUpdateQuantity={(qty) =>
                    void updateCartItemQuantity(
                      item.productId,
                      item.variantId,
                      qty
                    )
                  }
                  onRemove={() =>
                    void removeCartItem(item.productId, item.variantId)
                  }
                  onChangeVariant={
                    item.variantId
                      ? (newVarId) =>
                          void changeCartVariant(
                            item.productId,
                            item.variantId!,
                            newVarId
                          )
                      : undefined
                  }
                />
              ))}
            </ul>
          </div>

          {/* Order Summary Sidebar */}
          <aside className="lg:col-span-4">
            <div className="sticky top-24 flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-5 sm:p-6">
              <div>
                <h2 className="font-display text-2xl font-medium text-charcoal">
                  Order Summary
                </h2>
                <p className="mt-1 text-xs text-muted-brown">
                  {quote.itemCount} {quote.itemCount === 1 ? "item" : "items"}{" "}
                  in your bag
                </p>
              </div>

              <CouponForm
                appliedCoupon={quote.appliedCoupon}
                couponError={quote.couponError}
                isApplying={isSyncingCart}
                onApply={(code) => void applyCoupon(code)}
                onRemove={() => void removeCoupon()}
              />

              <div className="border-t border-beige pt-4">
                <CartSummary
                  quote={quote}
                  showTaxBreakdown
                  serverVerified={dbConfigured}
                />
              </div>

              {quote.hasBlockingIssues && (
                <p className="rounded-editorial border border-error/40 bg-error-bg/40 px-3 py-2 text-xs text-error">
                  Remove unavailable or out-of-stock items before proceeding to
                  checkout.
                </p>
              )}

              <div className="flex flex-col gap-2.5">
                <Button
                  variant="primary"
                  size="lg"
                  fullWidth
                  disabled={
                    isSyncingCart ||
                    quote.hasBlockingIssues ||
                    quote.payableItemCount === 0
                  }
                  onClick={() => {
                    router.push("/checkout");
                  }}
                >
                  Proceed to Checkout
                </Button>
                <Link
                  href="/shop"
                  className="inline-flex h-11 w-full items-center justify-center rounded-editorial border border-beige bg-transparent px-4 text-xs font-medium uppercase tracking-[0.12em] text-charcoal transition-colors hover:bg-beige/40"
                >
                  Continue Shopping
                </Link>
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
