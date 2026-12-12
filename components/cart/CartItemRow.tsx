"use client";

import * as React from "react";
import Image from "next/image";
import Link from "next/link";
import { AlertTriangle, Minus, Plus, Trash2 } from "lucide-react";
import { Badge, Price } from "@/components/ui";
import { CART_LIMITS } from "@/lib/config/commerce";
import { cn } from "@/lib/utils";
import type { ValidatedCartItem } from "@/types";

export interface CartItemRowProps {
  item: ValidatedCartItem;
  compact?: boolean;
  isBusy?: boolean;
  onUpdateQuantity: (quantity: number) => void;
  onRemove: () => void;
  onChangeVariant?: (newVariantId: string) => void;
  onNavigate?: () => void;
}

export function CartItemRow({
  item,
  compact = false,
  isBusy = false,
  onUpdateQuantity,
  onRemove,
  onChangeVariant,
  onNavigate,
}: CartItemRowProps) {
  const isOutOfStock = item.availableStock <= 0;
  const maxQty = Math.min(CART_LIMITS.maxQuantityPerVariant, item.availableStock);
  const isLowStock = !isOutOfStock && item.availableStock <= 5;

  return (
    <li
      className={cn(
        "flex gap-3.5 rounded-card border bg-pure-white transition-opacity",
        compact ? "p-3" : "p-4 sm:p-5",
        isOutOfStock ? "border-error/40 bg-error-bg/20" : "border-beige",
        isBusy && "opacity-70"
      )}
    >
      <Link
        href={`/product/${item.slug}`}
        onClick={onNavigate}
        className={cn(
          "relative shrink-0 overflow-hidden rounded-editorial bg-beige-soft",
          compact ? "h-24 w-20" : "h-28 w-22 sm:h-32 sm:w-26"
        )}
      >
        <Image
          src={item.image}
          alt={item.imageAlt}
          fill
          sizes={compact ? "80px" : "110px"}
          className="object-cover"
        />
      </Link>

      <div className="flex flex-1 flex-col justify-between gap-2 min-w-0">
        {/* Top Row: Brand, Title & Remove */}
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="text-[11px] font-medium uppercase tracking-[0.1em] text-muted-brown truncate">
              {item.brand}
            </p>
            <Link
              href={`/product/${item.slug}`}
              onClick={onNavigate}
              className={cn(
                "block font-medium text-charcoal hover:underline underline-offset-4",
                compact ? "truncate text-sm" : "font-display text-xl leading-snug"
              )}
            >
              {item.name}
            </Link>
          </div>

          <button
            type="button"
            disabled={isBusy}
            onClick={onRemove}
            aria-label={`Remove ${item.name} from bag`}
            className="inline-flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-subtle text-muted-brown transition-colors hover:bg-beige/40 hover:text-error disabled:opacity-40"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* Variant Selection (Color / Size) */}
        {item.availableVariants.length > 1 && onChangeVariant ? (
          <div className="flex flex-wrap items-center gap-2">
            <label className="sr-only" htmlFor={`cart-var-${item.variantId}`}>
              Select variant for {item.name}
            </label>
            <select
              id={`cart-var-${item.variantId}`}
              disabled={isBusy}
              value={item.variantId ?? ""}
              onChange={(event) => onChangeVariant(event.target.value)}
              className="h-8 max-w-full cursor-pointer rounded-editorial border border-beige bg-warm-white px-2.5 text-xs text-charcoal focus:border-charcoal focus:outline-none"
            >
              {item.availableVariants.map((variant) => (
                <option
                  key={variant.id}
                  value={variant.id}
                  disabled={variant.stock <= 0 && variant.id !== item.variantId}
                >
                  {variant.color} · {variant.size}
                  {variant.stock <= 0 ? " (Out of stock)" : ""}
                </option>
              ))}
            </select>
          </div>
        ) : (
          (item.color || item.size) && (
            <p className="text-xs text-muted-brown">
              {[item.color, item.size].filter(Boolean).join(" · ")}
            </p>
          )
        )}

        {/* Server Validation Issue / Stock Status */}
        {item.issue && (
          <div
            role="status"
            className={cn(
              "flex items-start gap-1.5 rounded-editorial px-2.5 py-1.5 text-[11px]",
              item.issue.code === "OUT_OF_STOCK"
                ? "bg-error-bg text-error"
                : "bg-warning-bg text-warning"
            )}
          >
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{item.issue.message}</span>
          </div>
        )}

        {!item.issue && isLowStock && (
          <Badge variant="warning" size="sm" className="w-fit">
            Only {item.availableStock} left
          </Badge>
        )}

        {/* Bottom Row: Quantity Controls & Server Line Price */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="inline-flex items-center rounded-editorial border border-beige bg-warm-white">
            <button
              type="button"
              disabled={isBusy || isOutOfStock || item.quantity <= 1}
              onClick={() => onUpdateQuantity(item.quantity - 1)}
              aria-label={`Decrease quantity of ${item.name}`}
              className="inline-flex h-8 w-8 cursor-pointer items-center justify-center text-charcoal transition-colors hover:bg-beige/40 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Minus className="h-3 w-3" aria-hidden="true" />
            </button>
            <span className="w-8 text-center text-xs font-medium tabular-nums">
              {isOutOfStock ? 0 : item.quantity}
            </span>
            <button
              type="button"
              disabled={isBusy || isOutOfStock || item.quantity >= maxQty}
              onClick={() => onUpdateQuantity(item.quantity + 1)}
              aria-label={`Increase quantity of ${item.name}`}
              className="inline-flex h-8 w-8 cursor-pointer items-center justify-center text-charcoal transition-colors hover:bg-beige/40 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Plus className="h-3 w-3" aria-hidden="true" />
            </button>
          </div>

          <div className="flex flex-col items-end">
            <Price
              amount={isOutOfStock ? item.price : item.lineTotal}
              compareAtAmount={
                !isOutOfStock && item.originalPrice
                  ? item.originalPrice * item.quantity
                  : null
              }
              showDiscount={false}
              size={compact ? "sm" : "md"}
            />
            {item.quantity > 1 && !isOutOfStock && (
              <span className="text-[11px] text-muted-brown">
                ₹{item.price.toLocaleString("en-IN")} each
              </span>
            )}
          </div>
        </div>
      </div>
    </li>
  );
}
