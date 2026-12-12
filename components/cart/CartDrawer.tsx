"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, ShoppingBag } from "lucide-react";
import { Badge, Button, Drawer, Skeleton } from "@/components/ui";
import type { ServerCartQuote } from "@/types";
import { CartItemRow } from "./CartItemRow";
import { CartSummary } from "./CartSummary";
import { CouponForm } from "./CouponForm";

export interface CartDrawerProps {
  open: boolean;
  onClose: () => void;
  quote: ServerCartQuote;
  isSyncing: boolean;
  isAuthenticated: boolean;
  dbConfigured: boolean;
  onUpdateQuantity: (
    productId: string,
    variantId: string | undefined,
    quantity: number
  ) => void;
  onRemoveItem: (productId: string, variantId: string | undefined) => void;
  onChangeVariant: (
    productId: string,
    oldVariantId: string,
    newVariantId: string
  ) => void;
  onClearCart: () => void;
  onApplyCoupon: (code: string) => void;
  onRemoveCoupon: () => void;
}

export function CartDrawer({
  open,
  onClose,
  quote,
  isSyncing,
  isAuthenticated,
  dbConfigured,
  onUpdateQuantity,
  onRemoveItem,
  onChangeVariant,
  onClearCart,
  onApplyCoupon,
  onRemoveCoupon,
}: CartDrawerProps) {
  const router = useRouter();

  return (
    <Drawer
      open={open}
      onClose={onClose}
      side="right"
      size="md"
      title="Shopping Bag"
      subtitle={
        quote.itemCount > 0
          ? `${quote.itemCount} ${quote.itemCount === 1 ? "item" : "items"} · ${
              isAuthenticated ? "Account Synced" : "Guest Bag"
            }`
          : isAuthenticated
            ? "Account Bag"
            : "Guest Bag"
      }
      footer={
        quote.items.length > 0 ? (
          <div className="flex flex-col gap-3">
            <CartSummary
              quote={quote}
              showTaxBreakdown={false}
              serverVerified={dbConfigured}
            />
            <div className="grid grid-cols-2 gap-2.5">
              <Link
                href="/cart"
                onClick={onClose}
                className="inline-flex h-11 items-center justify-center rounded-editorial border border-beige bg-transparent px-4 text-xs font-medium uppercase tracking-[0.1em] text-charcoal transition-colors hover:bg-beige/40"
              >
                View Full Bag
              </Link>
              <Button
                variant="primary"
                disabled={quote.hasBlockingIssues || quote.payableItemCount === 0}
                onClick={() => {
                  onClose();
                  router.push("/checkout");
                }}
              >
                Checkout
              </Button>
            </div>
          </div>
        ) : (
          <Link
            href="/shop"
            onClick={onClose}
            className="inline-flex h-11 w-full items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.1em] text-warm-white transition-colors hover:bg-charcoal/90"
          >
            Explore Shop All
          </Link>
        )
      }
    >
      {!dbConfigured && (
        <div
          role="alert"
          className="mb-4 flex items-start gap-2.5 rounded-editorial border border-warning/40 bg-warning-bg p-3.5 text-xs text-warning"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Supabase is not configured in <code>.env.local</code>. Showing local
            guest bag only — server price, stock, and coupon verification
            require Postgres.
          </span>
        </div>
      )}

      {isSyncing && quote.items.length === 0 ? (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-28 w-full" rounded="card" />
          <Skeleton className="h-28 w-full" rounded="card" />
        </div>
      ) : quote.items.length === 0 ? (
        <div className="flex flex-col items-center justify-center gap-4 py-16 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-full border border-beige bg-pure-white text-muted-brown">
            <ShoppingBag className="h-6 w-6" aria-hidden="true" />
          </div>
          <div className="flex flex-col gap-1">
            <p className="font-display text-2xl text-charcoal">
              Your bag is empty
            </p>
            <p className="max-w-xs text-sm text-muted-brown">
              Explore curated fashion, home objects, beauty rituals, and modern
              essentials.
            </p>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="flex items-center justify-between gap-2">
            <Badge variant={isAuthenticated ? "success" : "demo"}>
              {isAuthenticated ? "Synced to Account" : "Guest Bag · Local"}
            </Badge>
            <button
              type="button"
              onClick={onClearCart}
              className="cursor-pointer text-xs uppercase tracking-[0.08em] text-muted-brown underline-offset-4 hover:text-charcoal hover:underline"
            >
              Clear All
            </button>
          </div>

          {!isAuthenticated && (
            <p className="rounded-editorial border border-beige bg-pure-white px-3 py-2 text-xs text-muted-brown">
              <Link
                href="/auth/login?next=/cart"
                onClick={onClose}
                className="font-medium text-charcoal underline underline-offset-4"
              >
                Sign in
              </Link>{" "}
              to save your bag permanently — guest items merge automatically.
            </p>
          )}

          <ul className="flex flex-col gap-3">
            {quote.items.map((item) => (
              <CartItemRow
                key={`${item.productId}::${item.variantId ?? ""}`}
                item={item}
                compact
                isBusy={isSyncing}
                onUpdateQuantity={(qty) =>
                  onUpdateQuantity(item.productId, item.variantId, qty)
                }
                onRemove={() => onRemoveItem(item.productId, item.variantId)}
                onChangeVariant={
                  item.variantId
                    ? (newVarId) =>
                        onChangeVariant(
                          item.productId,
                          item.variantId!,
                          newVarId
                        )
                    : undefined
                }
                onNavigate={onClose}
              />
            ))}
          </ul>

          <div className="border-t border-beige pt-4">
            <CouponForm
              appliedCoupon={quote.appliedCoupon}
              couponError={quote.couponError}
              isApplying={isSyncing}
              onApply={onApplyCoupon}
              onRemove={onRemoveCoupon}
            />
          </div>
        </div>
      )}
    </Drawer>
  );
}
