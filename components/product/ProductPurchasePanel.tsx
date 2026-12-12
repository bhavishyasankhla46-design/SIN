"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Heart, Minus, Plus, RotateCcw, ShieldCheck, ShoppingBag, Zap } from "lucide-react";
import { useStorefront } from "@/components/layout";
import { Badge, Button, Price, Rating } from "@/components/ui";
import { cn } from "@/lib/utils";
import type { Product, ProductVariant } from "@/types";
import { PincodeChecker } from "./PincodeChecker";

export interface ProductPurchasePanelProps {
  product: Product;
}

export function ProductPurchasePanel({ product }: ProductPurchasePanelProps) {
  const router = useRouter();
  const { addToCart, toggleWishlist, isWishlisted } = useStorefront();

  const variants = product.variants;
  const initialVariant =
    variants.find((v) => v.stock > 0) ?? variants[0] ?? null;

  const [selectedColor, setSelectedColor] = React.useState<string>(
    initialVariant?.color ?? ""
  );
  const [selectedSize, setSelectedSize] = React.useState<string>(
    initialVariant?.size ?? ""
  );
  const [quantity, setQuantity] = React.useState<number>(1);

  const uniqueColors = React.useMemo(() => {
    const map = new Map<string, string | undefined>();
    for (const v of variants) {
      if (!map.has(v.color)) map.set(v.color, v.colorHex);
    }
    return Array.from(map.entries()).map(([name, hex]) => ({ name, hex }));
  }, [variants]);

  const sizesForColor = React.useMemo(() => {
    if (!selectedColor) return variants;
    const matching = variants.filter((v) => v.color === selectedColor);
    return matching.length > 0 ? matching : variants;
  }, [variants, selectedColor]);

  const activeVariant: ProductVariant | null = React.useMemo(() => {
    return (
      variants.find(
        (v) => v.color === selectedColor && v.size === selectedSize
      ) ??
      sizesForColor[0] ??
      variants[0] ??
      null
    );
  }, [variants, sizesForColor, selectedColor, selectedSize]);

  const activeStock = activeVariant ? activeVariant.stock : product.stock;
  const isOutOfStock = activeStock <= 0;
  const isLowStock = activeStock > 0 && activeStock <= 5;
  const maxSelectableQty = Math.max(1, Math.min(10, activeStock));
  const safeQuantity = Math.min(quantity, maxSelectableQty);

  const handleSelectColor = (color: string) => {
    setSelectedColor(color);
    const availableInColor = variants.filter((v) => v.color === color);
    if (
      availableInColor.length > 0 &&
      !availableInColor.some((v) => v.size === selectedSize)
    ) {
      const preferred =
        availableInColor.find((v) => v.stock > 0) ?? availableInColor[0];
      setSelectedSize(preferred.size);
    }
    setQuantity(1);
  };

  const handleSelectSize = (size: string) => {
    setSelectedSize(size);
    setQuantity(1);
  };

  const handleAddToCart = () => {
    if (isOutOfStock) return;
    addToCart(product, safeQuantity, activeVariant ?? undefined);
  };

  const handleBuyNow = () => {
    if (isOutOfStock) return;
    addToCart(product, safeQuantity, activeVariant ?? undefined);
    router.push("/checkout");
  };

  const wishlisted = isWishlisted(product.id);

  return (
    <div className="flex flex-col gap-6">
      {/* Header Summary */}
      <div className="flex flex-col gap-2.5 border-b border-beige pb-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted-brown">
            {product.brand} · {product.categoryName} · {product.subcategoryName}
          </p>
          {activeVariant && (
            <span className="font-mono text-[11px] text-muted-brown">
              SKU: {activeVariant.sku}
            </span>
          )}
        </div>

        <h1 className="font-display text-3xl font-medium tracking-tight text-charcoal sm:text-5xl">
          {product.name}
        </h1>

        <div className="flex flex-wrap items-center gap-3 pt-1">
          <Rating
            value={product.rating}
            reviewCount={product.reviewCount}
            size="md"
          />
          {isOutOfStock ? (
            <Badge variant="error" size="md">
              Out of Stock
            </Badge>
          ) : isLowStock ? (
            <Badge variant="warning" size="md">
              Low Stock · Only {activeStock} left
            </Badge>
          ) : (
            <Badge variant="success" size="md">
              In Stock · Ready to Ship
            </Badge>
          )}
        </div>

        <div className="pt-2">
          <Price
            amount={product.price}
            compareAtAmount={product.originalPrice}
            size="lg"
          />
          <p className="mt-1 text-[11px] text-muted-brown">
            Inclusive of all taxes · INR (₹)
          </p>
        </div>
      </div>

      <p className="text-sm leading-relaxed text-charcoal/85 sm:text-base">
        {product.description}
      </p>

      {/* Color Selector */}
      {uniqueColors.length > 0 && (
        <div className="flex flex-col gap-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
              Color:{" "}
              <span className="font-normal text-muted-brown">
                {activeVariant?.color ?? selectedColor}
              </span>
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {uniqueColors.map((color) => {
              const isSelected =
                (activeVariant?.color ?? selectedColor) === color.name;
              return (
                <button
                  key={color.name}
                  type="button"
                  onClick={() => handleSelectColor(color.name)}
                  aria-pressed={isSelected}
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-2 rounded-editorial border px-3 py-2 text-xs transition-all",
                    isSelected
                      ? "border-charcoal bg-charcoal text-warm-white font-medium"
                      : "border-beige bg-pure-white text-charcoal hover:border-muted-brown"
                  )}
                >
                  {color.hex && (
                    <span
                      className="h-3.5 w-3.5 rounded-full border border-beige/90"
                      style={{ backgroundColor: color.hex }}
                      aria-hidden="true"
                    />
                  )}
                  <span>{color.name}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Size Selector */}
      {sizesForColor.length > 0 && (
        <div className="flex flex-col gap-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
              Size / Option:{" "}
              <span className="font-normal text-muted-brown">
                {activeVariant?.size ?? selectedSize}
              </span>
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {sizesForColor.map((variant) => {
              const isSelected = activeVariant?.id === variant.id;
              const variantOos = variant.stock <= 0;
              return (
                <button
                  key={variant.id}
                  type="button"
                  onClick={() => handleSelectSize(variant.size)}
                  aria-pressed={isSelected}
                  className={cn(
                    "relative cursor-pointer rounded-editorial border px-3.5 py-2 text-xs transition-all",
                    isSelected
                      ? "border-charcoal bg-charcoal text-warm-white font-medium"
                      : "border-beige bg-pure-white text-charcoal hover:border-muted-brown",
                    variantOos && !isSelected && "opacity-55 line-through"
                  )}
                >
                  {variant.size}
                  {variantOos && (
                    <span className="ml-1.5 text-[10px] no-underline opacity-80">
                      (OOS)
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Quantity & Primary Actions */}
      <div className="flex flex-col gap-3">
        <div className="flex items-center gap-3">
          <span className="text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
            Quantity
          </span>
          <div className="inline-flex items-center rounded-editorial border border-beige bg-pure-white">
            <button
              type="button"
              disabled={isOutOfStock || safeQuantity <= 1}
              onClick={() => setQuantity((q) => Math.max(1, q - 1))}
              aria-label="Decrease quantity"
              className="inline-flex h-10 w-10 cursor-pointer items-center justify-center text-charcoal transition-colors hover:bg-beige/40 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Minus className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <span className="w-10 text-center text-sm font-medium tabular-nums">
              {isOutOfStock ? 0 : safeQuantity}
            </span>
            <button
              type="button"
              disabled={isOutOfStock || safeQuantity >= maxSelectableQty}
              onClick={() =>
                setQuantity((q) => Math.min(maxSelectableQty, q + 1))
              }
              aria-label="Increase quantity"
              className="inline-flex h-10 w-10 cursor-pointer items-center justify-center text-charcoal transition-colors hover:bg-beige/40 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
          {!isOutOfStock && (
            <span className="text-xs text-muted-brown">
              Max {maxSelectableQty} per order
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Button
            variant="primary"
            size="lg"
            fullWidth
            disabled={isOutOfStock}
            onClick={handleAddToCart}
            leftIcon={<ShoppingBag className="h-4 w-4" />}
          >
            {isOutOfStock ? "Out of Stock" : "Add to Cart"}
          </Button>

          <Button
            variant="secondary"
            size="lg"
            fullWidth
            disabled={isOutOfStock}
            onClick={handleBuyNow}
            leftIcon={<Zap className="h-4 w-4" />}
            className="border-charcoal hover:bg-charcoal hover:text-warm-white"
          >
            Buy Now
          </Button>
        </div>

        <Button
          variant="ghost"
          size="md"
          fullWidth
          onClick={() => toggleWishlist(product)}
          aria-pressed={wishlisted}
          leftIcon={
            <Heart
              className={cn(
                "h-4 w-4",
                wishlisted && "fill-charcoal text-charcoal"
              )}
            />
          }
          className="border border-beige"
        >
          {wishlisted ? "Saved in Wishlist" : "Add to Wishlist"}
        </Button>
      </div>

      {/* Indian PIN Code Delivery Checker */}
      <PincodeChecker itemPrice={product.price} />

      {/* Returns & Authenticity Summary */}
      <div className="grid gap-3 rounded-card border border-beige bg-pure-white p-4 text-xs sm:grid-cols-2">
        <div className="flex items-start gap-2.5">
          <RotateCcw
            className="mt-0.5 h-4 w-4 shrink-0 text-charcoal"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold uppercase tracking-[0.08em] text-charcoal">
              14-Day Easy Returns
            </p>
            <p className="mt-0.5 text-muted-brown">
              Complimentary reverse pickup on eligible unused items in original
              packaging.
            </p>
          </div>
        </div>

        <div className="flex items-start gap-2.5">
          <ShieldCheck
            className="mt-0.5 h-4 w-4 shrink-0 text-charcoal"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold uppercase tracking-[0.08em] text-charcoal">
              Demo Catalog Notice
            </p>
            <p className="mt-0.5 text-muted-brown">
              Temporary local bag & wishlist active until full Supabase cart &
              Razorpay checkout wiring.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
