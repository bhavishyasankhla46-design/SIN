"use client";

import * as React from "react";
import { Heart, ShoppingBag } from "lucide-react";
import { useStorefront } from "@/components/layout";
import { Button } from "@/components/ui";
import { cn } from "@/lib/utils";
import type { ProductItem } from "@/types";

export function ProductDetailActions({ product }: { product: ProductItem }) {
  const { addToCart, toggleWishlist, isWishlisted } = useStorefront();
  const wishlisted = isWishlisted(product.id);

  return (
    <div className="flex flex-col gap-3 sm:flex-row">
      <Button
        variant="primary"
        size="lg"
        fullWidth
        disabled={!product.inStock}
        onClick={() => addToCart(product, 1)}
        leftIcon={<ShoppingBag className="h-4 w-4" />}
      >
        {product.inStock ? "Add to Shopping Bag" : "Out of Stock"}
      </Button>

      <Button
        variant="secondary"
        size="lg"
        onClick={() => toggleWishlist(product)}
        aria-pressed={wishlisted}
        leftIcon={
          <Heart
            className={cn("h-4 w-4", wishlisted && "fill-charcoal text-charcoal")}
          />
        }
        className="sm:w-48 shrink-0"
      >
        {wishlisted ? "Saved" : "Wishlist"}
      </Button>
    </div>
  );
}
