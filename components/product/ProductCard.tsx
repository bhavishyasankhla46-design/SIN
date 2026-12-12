"use client";

import * as React from "react";
import Image from "next/image";
import Link from "next/link";
import { Heart, ShoppingBag } from "lucide-react";
import { useStorefront } from "@/components/layout";
import { Badge, Button, Price, Rating } from "@/components/ui";
import { cn } from "@/lib/utils";
import type { ProductItem } from "@/types";

export interface ProductCardProps {
  product: ProductItem;
  priority?: boolean;
  className?: string;
}

export function ProductCard({
  product,
  priority = false,
  className,
}: ProductCardProps) {
  const { addToCart, toggleWishlist, isWishlisted } = useStorefront();
  const wishlisted = isWishlisted(product.id);

  return (
    <article
      className={cn(
        "group flex flex-col overflow-hidden rounded-card border border-beige/80 bg-pure-white transition-all duration-300 hover:-translate-y-0.5 hover:border-muted-brown/80 hover:shadow-soft",
        className
      )}
    >
      {/* Image Container */}
      <div className="relative aspect-[3/4] w-full overflow-hidden bg-beige-soft">
        <Link
          href={`/product/${product.slug}`}
          className="block h-full w-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-charcoal"
        >
          <Image
            src={product.image}
            alt={product.imageAlt}
            fill
            sizes="(max-width: 640px) 50vw, (max-width: 1024px) 33vw, 25vw"
            priority={priority}
            loading={priority ? undefined : "lazy"}
            className="object-cover transition-transform duration-500 ease-out group-hover:scale-[1.04]"
          />
        </Link>

        {/* Top-left Badges */}
        <div className="pointer-events-none absolute left-3 top-3 flex flex-wrap items-center gap-1.5">
          {product.badge && (
            <Badge variant="charcoal" size="sm">
              {product.badge}
            </Badge>
          )}
          {product.isDemo && (
            <Badge
              variant="demo"
              size="sm"
              className="bg-warm-white/90 backdrop-blur-xs"
            >
              Demo
            </Badge>
          )}
        </div>

        {/* Top-right Wishlist Button */}
        <button
          type="button"
          onClick={() => toggleWishlist(product)}
          aria-pressed={wishlisted}
          aria-label={
            wishlisted
              ? `Remove ${product.name} from wishlist`
              : `Add ${product.name} to wishlist`
          }
          className={cn(
            "absolute right-3 top-3 inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-full border bg-pure-white/90 backdrop-blur-xs transition-all duration-200 hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-charcoal",
            wishlisted
              ? "border-charcoal text-charcoal"
              : "border-beige text-charcoal/80 hover:text-charcoal"
          )}
        >
          <Heart
            className={cn("h-4 w-4 transition-colors", wishlisted && "fill-charcoal")}
            aria-hidden="true"
          />
        </button>
      </div>

      {/* Product Details */}
      <div className="flex flex-1 flex-col justify-between gap-3 p-4">
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium uppercase tracking-[0.12em] text-muted-brown truncate">
              {product.brand}
            </span>
            <span className="text-[10px] uppercase tracking-[0.1em] text-muted-brown/80 shrink-0">
              {product.subcategoryName || product.categoryName}
            </span>
          </div>

          <Link
            href={`/product/${product.slug}`}
            className="font-display text-lg font-medium leading-snug text-charcoal decoration-charcoal/50 underline-offset-4 transition-colors hover:underline line-clamp-2"
          >
            {product.name}
          </Link>

          <Rating
            value={product.rating}
            reviewCount={product.reviewCount}
            size="sm"
          />
        </div>

        <div className="flex flex-col gap-3 pt-1">
          <Price
            amount={product.price}
            compareAtAmount={product.originalPrice}
            size="md"
          />

          <Button
            type="button"
            variant="secondary"
            size="sm"
            fullWidth
            disabled={!product.inStock}
            onClick={() => addToCart(product, 1)}
            leftIcon={<ShoppingBag className="h-3.5 w-3.5" />}
            className="transition-colors duration-200 group-hover:border-charcoal group-hover:bg-charcoal group-hover:text-warm-white"
          >
            {product.inStock ? "Add to Cart" : "Out of Stock"}
          </Button>
        </div>
      </div>
    </article>
  );
}
