"use client";

import * as React from "react";
import { usePathname } from "next/navigation";
import { CartDrawer } from "@/components/cart";
import { ToastProvider, useToast } from "@/components/ui";
import {
  CART_LIMITS,
  SHIPPING_CONFIG,
  TAX_CONFIG,
  calculateShippingFee,
} from "@/lib/config/commerce";
import type {
  CartItem,
  Product,
  ProductItem,
  ProductVariant,
  ServerCartQuote,
  ValidatedCartItem,
} from "@/types";

const CART_STORAGE_KEY = "velzora_demo_cart_v1";
const WISHLIST_STORAGE_KEY = "velzora_demo_wishlist_v1";
const COUPON_STORAGE_KEY = "velzora_coupon_code_v1";
const STORE_EVENT = "velzora:store-updated";

const EMPTY_CART: CartItem[] = [];
const EMPTY_WISHLIST: string[] = [];

const EMPTY_QUOTE: ServerCartQuote = {
  items: [],
  itemCount: 0,
  payableItemCount: 0,
  subtotal: 0,
  discountAmount: 0,
  shippingAmount: 0,
  freeShippingThreshold: SHIPPING_CONFIG.freeShippingThreshold,
  amountToFreeShipping: SHIPPING_CONFIG.freeShippingThreshold,
  taxSummary: {
    totalTax: 0,
    cgstEstimate: 0,
    sgstEstimate: 0,
    igstEstimate: 0,
    label: TAX_CONFIG.placeholderLabel,
    disclaimer: TAX_CONFIG.disclaimer,
  },
  total: 0,
  currency: SHIPPING_CONFIG.currency,
  appliedCoupon: null,
  notices: [],
  hasBlockingIssues: false,
};

let cachedCartRaw: string | null | undefined;
let cachedCartParsed: CartItem[] = EMPTY_CART;

let cachedWishlistRaw: string | null | undefined;
let cachedWishlistParsed: string[] = EMPTY_WISHLIST;

let cachedCouponRaw: string | null | undefined;
let cachedCouponParsed = "";

function emitStoreUpdate() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(STORE_EVENT));
  }
}

function readStoredCart(): CartItem[] {
  if (typeof window === "undefined") return EMPTY_CART;
  try {
    const raw = window.localStorage.getItem(CART_STORAGE_KEY);
    if (raw === cachedCartRaw) return cachedCartParsed;
    cachedCartRaw = raw;
    if (!raw) {
      cachedCartParsed = EMPTY_CART;
      return cachedCartParsed;
    }
    const parsed = JSON.parse(raw) as unknown;
    cachedCartParsed = Array.isArray(parsed) ? (parsed as CartItem[]) : EMPTY_CART;
    return cachedCartParsed;
  } catch {
    cachedCartRaw = null;
    cachedCartParsed = EMPTY_CART;
    return EMPTY_CART;
  }
}

function writeStoredCart(items: CartItem[]) {
  if (typeof window === "undefined") return;
  try {
    if (items.length === 0) {
      window.localStorage.removeItem(CART_STORAGE_KEY);
      cachedCartRaw = null;
      cachedCartParsed = EMPTY_CART;
    } else {
      const raw = JSON.stringify(items);
      window.localStorage.setItem(CART_STORAGE_KEY, raw);
      cachedCartRaw = raw;
      cachedCartParsed = items;
    }
  } catch {
    // Ignore storage quota errors
  }
  emitStoreUpdate();
}

function readStoredWishlist(): string[] {
  if (typeof window === "undefined") return EMPTY_WISHLIST;
  try {
    const raw = window.localStorage.getItem(WISHLIST_STORAGE_KEY);
    if (raw === cachedWishlistRaw) return cachedWishlistParsed;
    cachedWishlistRaw = raw;
    if (!raw) {
      cachedWishlistParsed = EMPTY_WISHLIST;
      return cachedWishlistParsed;
    }
    const parsed = JSON.parse(raw) as unknown;
    cachedWishlistParsed = Array.isArray(parsed)
      ? (parsed as string[])
      : EMPTY_WISHLIST;
    return cachedWishlistParsed;
  } catch {
    cachedWishlistRaw = null;
    cachedWishlistParsed = EMPTY_WISHLIST;
    return EMPTY_WISHLIST;
  }
}

function writeStoredWishlist(ids: string[]) {
  if (typeof window === "undefined") return;
  try {
    if (ids.length === 0) {
      window.localStorage.removeItem(WISHLIST_STORAGE_KEY);
      cachedWishlistRaw = null;
      cachedWishlistParsed = EMPTY_WISHLIST;
    } else {
      const raw = JSON.stringify(ids);
      window.localStorage.setItem(WISHLIST_STORAGE_KEY, raw);
      cachedWishlistRaw = raw;
      cachedWishlistParsed = ids;
    }
  } catch {
    // Ignore storage quota errors
  }
  emitStoreUpdate();
}

function readStoredCoupon(): string {
  if (typeof window === "undefined") return "";
  try {
    const raw = window.localStorage.getItem(COUPON_STORAGE_KEY);
    if (raw === cachedCouponRaw) return cachedCouponParsed;
    cachedCouponRaw = raw;
    cachedCouponParsed = raw ? raw.trim().toUpperCase() : "";
    return cachedCouponParsed;
  } catch {
    return "";
  }
}

function writeStoredCoupon(code: string | null) {
  if (typeof window === "undefined") return;
  try {
    const normalized = code?.trim().toUpperCase() || "";
    if (!normalized) {
      window.localStorage.removeItem(COUPON_STORAGE_KEY);
      cachedCouponRaw = null;
      cachedCouponParsed = "";
    } else {
      window.localStorage.setItem(COUPON_STORAGE_KEY, normalized);
      cachedCouponRaw = normalized;
      cachedCouponParsed = normalized;
    }
  } catch {
    // Ignore storage quota errors
  }
  emitStoreUpdate();
}

function subscribeStore(callback: () => void) {
  if (typeof window === "undefined") return () => {};
  const handler = () => callback();
  window.addEventListener("storage", handler);
  window.addEventListener(STORE_EVENT, handler);
  return () => {
    window.removeEventListener("storage", handler);
    window.removeEventListener(STORE_EVENT, handler);
  };
}

function getCartKey(productId: string, variantId?: string) {
  return `${productId}::${variantId ?? "default"}`;
}

function buildFallbackQuote(
  items: CartItem[],
  couponCode: string
): ServerCartQuote {
  const validated: ValidatedCartItem[] = items.map((item) => {
    const lineTotal = item.price * item.quantity;
    const gstRatePercent = 12;
    const lineTaxAmount = Number(
      ((lineTotal * gstRatePercent) / (100 + gstRatePercent)).toFixed(2)
    );
    return {
      ...item,
      availableStock: CART_LIMITS.maxQuantityPerVariant,
      gstRatePercent,
      hsnCode: null,
      lineTotal,
      lineTaxAmount,
      availableVariants: [],
    };
  });

  const itemCount = validated.reduce((sum, item) => sum + item.quantity, 0);
  const subtotal = validated.reduce((sum, item) => sum + item.lineTotal, 0);
  const totalTax = Number(
    validated.reduce((sum, item) => sum + item.lineTaxAmount, 0).toFixed(2)
  );
  const halfTax = Number((totalTax / 2).toFixed(2));
  const shippingAmount = calculateShippingFee(subtotal);
  const amountToFreeShipping = Math.max(
    0,
    SHIPPING_CONFIG.freeShippingThreshold - subtotal
  );

  return {
    items: validated,
    itemCount,
    payableItemCount: itemCount,
    subtotal,
    discountAmount: 0,
    shippingAmount,
    freeShippingThreshold: SHIPPING_CONFIG.freeShippingThreshold,
    amountToFreeShipping,
    taxSummary: {
      totalTax,
      cgstEstimate: halfTax,
      sgstEstimate: Number((totalTax - halfTax).toFixed(2)),
      igstEstimate: totalTax,
      label: TAX_CONFIG.placeholderLabel,
      disclaimer: TAX_CONFIG.disclaimer,
    },
    total: subtotal + shippingAmount,
    currency: SHIPPING_CONFIG.currency,
    appliedCoupon: null,
    couponError: couponCode
      ? "Connect Supabase in .env.local to validate and apply coupons."
      : undefined,
    notices: [],
    hasBlockingIssues: false,
  };
}

export interface StorefrontContextValue {
  cartItems: CartItem[];
  cartCount: number;
  cartSubtotal: number;
  quote: ServerCartQuote;
  isSyncingCart: boolean;
  isSyncingWishlist: boolean;
  isAuthenticated: boolean;
  dbConfigured: boolean;
  appliedCouponCode: string;
  wishlistIds: string[];
  wishlistProducts: Product[];
  wishlistCount: number;
  isBagOpen: boolean;
  openBag: () => void;
  closeBag: () => void;
  addToCart: (
    product: ProductItem,
    quantity?: number,
    variant?: ProductVariant
  ) => void;
  updateQuantity: (cartKey: string, quantity: number) => void;
  updateCartItemQuantity: (
    productId: string,
    variantId: string | undefined,
    quantity: number
  ) => Promise<void>;
  removeFromCart: (cartKey: string) => void;
  removeCartItem: (
    productId: string,
    variantId: string | undefined
  ) => Promise<void>;
  changeCartVariant: (
    productId: string,
    oldVariantId: string,
    newVariantId: string
  ) => Promise<void>;
  clearCart: () => Promise<void>;
  applyCoupon: (code: string) => Promise<void>;
  removeCoupon: () => Promise<void>;
  refreshCart: (shippingMethod?: "standard" | "express") => Promise<void>;
  toggleWishlist: (product: ProductItem) => void;
  moveWishlistToCart: (product: ProductItem) => Promise<void>;
  isWishlisted: (productId: string) => boolean;
}

const StorefrontContext = React.createContext<StorefrontContextValue | null>(
  null
);

function RoutePathnameWatcher({
  onRouteChange,
}: {
  onRouteChange: (pathname: string) => void;
}) {
  const pathname = usePathname();

  React.useEffect(() => {
    onRouteChange(pathname);
  }, [pathname, onRouteChange]);

  return null;
}

function StorefrontStateProvider({ children }: { children: React.ReactNode }) {
  const [routePathname, setRoutePathname] = React.useState("");
  const { toast } = useToast();

  const guestCartItems = React.useSyncExternalStore(
    subscribeStore,
    readStoredCart,
    () => EMPTY_CART
  );
  const guestWishlistIds = React.useSyncExternalStore(
    subscribeStore,
    readStoredWishlist,
    () => EMPTY_WISHLIST
  );
  const couponCode = React.useSyncExternalStore(
    subscribeStore,
    readStoredCoupon,
    () => ""
  );

  const [isBagOpen, setIsBagOpen] = React.useState(false);
  const [isAuthenticated, setIsAuthenticated] = React.useState(false);
  const [dbConfigured, setDbConfigured] = React.useState(true);
  const [serverQuote, setServerQuote] = React.useState<ServerCartQuote | null>(
    null
  );
  const [isSyncingCart, setIsSyncingCart] = React.useState(false);
  const [isSyncingWishlist, setIsSyncingWishlist] = React.useState(false);
  const [authWishlistIds, setAuthWishlistIds] = React.useState<string[]>([]);
  const [authWishlistProducts, setAuthWishlistProducts] = React.useState<
    Product[]
  >([]);

  const surfaceNotices = React.useCallback(
    (notices: string[]) => {
      for (const notice of notices.slice(0, 3)) {
        toast({
          variant: "info",
          title: "Bag Updated",
          description: notice,
        });
      }
    },
    [toast]
  );

  // Sync auth session, guest->account merge on login, and quote on mount/route/cart changes
  React.useEffect(() => {
    let cancelled = false;

    async function syncSessionAndStores() {
      try {
        const authRes = await fetch("/api/auth/me", { cache: "no-store" });
        const authData = (await authRes.json()) as {
          configured?: boolean;
          user?: { id: string } | null;
        };

        if (cancelled) return;

        if (authData.configured === false) {
          setDbConfigured(false);
          setIsAuthenticated(false);
          setServerQuote(null);
          return;
        }

        const loggedIn = Boolean(authData.user?.id);
        setIsAuthenticated(loggedIn);

        if (loggedIn) {
          const currentGuestCart = readStoredCart();
          const currentGuestWishlist = readStoredWishlist();
          const activeCoupon = readStoredCoupon();

          const cartPromise =
            currentGuestCart.length > 0
              ? fetch("/api/cart", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    action: "merge",
                    guestItems: currentGuestCart.map((item) => ({
                      productId: item.productId,
                      variantId: item.variantId,
                      quantity: item.quantity,
                      expectedPrice: item.price,
                    })),
                    couponCode: activeCoupon || null,
                  }),
                })
              : fetch(
                  `/api/cart${
                    activeCoupon
                      ? `?coupon=${encodeURIComponent(activeCoupon)}`
                      : ""
                  }`,
                  { cache: "no-store" }
                );

          const wishlistPromise =
            currentGuestWishlist.length > 0
              ? fetch("/api/wishlist", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    action: "merge",
                    productIds: currentGuestWishlist,
                  }),
                })
              : fetch("/api/wishlist", { cache: "no-store" });

          const [cartRes, wishlistRes] = await Promise.all([
            cartPromise,
            wishlistPromise,
          ]);

          if (cancelled) return;

          if (cartRes.status === 503 || wishlistRes.status === 503) {
            setDbConfigured(false);
            setIsAuthenticated(false);
            setServerQuote(null);
            return;
          }

          if (cartRes.ok) {
            const cartJson = (await cartRes.json()) as {
              configured?: boolean;
              quote?: ServerCartQuote;
            };
            if (cartJson.configured === false) {
              setDbConfigured(false);
            } else if (cartJson.quote) {
              setDbConfigured(true);
              setServerQuote(cartJson.quote);
              if (currentGuestCart.length > 0) {
                writeStoredCart([]);
                toast({
                  variant: "success",
                  title: "Guest bag merged",
                  description:
                    "Your saved guest items were merged into your account bag.",
                });
              }
              if (cartJson.quote.notices.length > 0) {
                surfaceNotices(cartJson.quote.notices);
              }
            }
          }

          if (wishlistRes.ok) {
            const wlJson = (await wishlistRes.json()) as {
              configured?: boolean;
              productIds?: string[];
              products?: Product[];
            };
            if (wlJson.configured !== false) {
              setAuthWishlistIds(wlJson.productIds ?? []);
              setAuthWishlistProducts(wlJson.products ?? []);
              if (currentGuestWishlist.length > 0) {
                writeStoredWishlist([]);
              }
            }
          }
          return;
        }

        // Guest flow: compute authoritative quote via server if items exist
        if (guestCartItems.length === 0) {
          setDbConfigured(true);
          setServerQuote(EMPTY_QUOTE);
          return;
        }

        const quoteRes = await fetch("/api/cart/quote", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            items: guestCartItems.map((item) => ({
              productId: item.productId,
              variantId: item.variantId,
              quantity: item.quantity,
              expectedPrice: item.price,
            })),
            couponCode: couponCode || null,
          }),
        });

        if (cancelled) return;

        if (quoteRes.status === 503) {
          setDbConfigured(false);
          setServerQuote(null);
          return;
        }

        if (quoteRes.ok) {
          const quoteJson = (await quoteRes.json()) as {
            configured?: boolean;
            quote?: ServerCartQuote;
          };
          if (quoteJson.configured === false) {
            setDbConfigured(false);
            setServerQuote(null);
          } else if (quoteJson.quote) {
            setDbConfigured(true);
            setServerQuote(quoteJson.quote);
          }
        }
      } catch {
        if (!cancelled) {
          setServerQuote(null);
        }
      }
    }

    syncSessionAndStores();

    return () => {
      cancelled = true;
    };
  }, [routePathname, guestCartItems, couponCode, surfaceNotices, toast]);

  const quote = React.useMemo<ServerCartQuote>(() => {
    if (!dbConfigured) {
      return buildFallbackQuote(guestCartItems, couponCode);
    }
    if (isAuthenticated) {
      return serverQuote ?? EMPTY_QUOTE;
    }
    if (guestCartItems.length === 0) {
      return EMPTY_QUOTE;
    }
    return serverQuote ?? buildFallbackQuote(guestCartItems, couponCode);
  }, [dbConfigured, isAuthenticated, guestCartItems, couponCode, serverQuote]);

  const cartItems = React.useMemo<CartItem[]>(() => {
    if (isAuthenticated && dbConfigured && serverQuote) {
      return serverQuote.items.map((item) => ({
        productId: item.productId,
        variantId: item.variantId,
        size: item.size,
        color: item.color,
        slug: item.slug,
        name: item.name,
        brand: item.brand,
        price: item.price,
        originalPrice: item.originalPrice,
        image: item.image,
        imageAlt: item.imageAlt,
        quantity: item.quantity,
      }));
    }
    return guestCartItems;
  }, [isAuthenticated, dbConfigured, serverQuote, guestCartItems]);

  const wishlistIds = isAuthenticated && dbConfigured ? authWishlistIds : guestWishlistIds;
  const cartCount = quote.itemCount;
  const cartSubtotal = quote.subtotal;
  const wishlistCount = wishlistIds.length;

  const openBag = React.useCallback(() => setIsBagOpen(true), []);
  const closeBag = React.useCallback(() => setIsBagOpen(false), []);

  const postAuthCart = React.useCallback(
    async (payload: Record<string, unknown>) => {
      setIsSyncingCart(true);
      try {
        const res = await fetch("/api/cart", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });

        if (res.status === 503) {
          setDbConfigured(false);
          return null;
        }

        const json = (await res.json()) as {
          error?: string;
          quote?: ServerCartQuote;
        };

        if (!res.ok) {
          toast({
            variant: "error",
            title: "Bag update failed",
            description: json.error ?? "Unable to update your shopping bag.",
          });
          return null;
        }

        if (json.quote) {
          setServerQuote(json.quote);
          if (json.quote.notices.length > 0) {
            surfaceNotices(json.quote.notices);
          }
          return json.quote;
        }
      } catch {
        toast({
          variant: "error",
          title: "Connection issue",
          description: "Unable to sync your shopping bag right now.",
        });
      } finally {
        setIsSyncingCart(false);
      }
      return null;
    },
    [surfaceNotices, toast]
  );

  const addToCart = React.useCallback(
    (product: ProductItem, quantity = 1, variant?: ProductVariant) => {
      const chosenVariant =
        variant ??
        product.variants.find((v) => v.stock > 0) ??
        product.variants[0];

      if (chosenVariant && chosenVariant.stock <= 0) {
        toast({
          variant: "warning",
          title: "Out of stock",
          description: `${product.name} is currently unavailable in that option.`,
        });
        return;
      }

      if (isAuthenticated && dbConfigured) {
        if (!chosenVariant?.id) {
          toast({
            variant: "error",
            title: "Variant required",
            description: "Please select an available variant on the product page.",
          });
          return;
        }
        void postAuthCart({
          action: "add",
          productId: product.id,
          variantId: chosenVariant.id,
          quantity: Math.min(CART_LIMITS.maxQuantityPerVariant, Math.max(1, quantity)),
          couponCode: readStoredCoupon() || null,
        }).then((updated) => {
          if (updated) {
            toast({
              variant: "success",
              title: "Added to bag",
              description: `${product.name}${
                chosenVariant ? ` (${chosenVariant.size})` : ""
              } added to your shopping bag.`,
            });
          }
        });
        return;
      }

      const current = readStoredCart();
      const targetKey = getCartKey(product.id, chosenVariant?.id);
      const existingIndex = current.findIndex(
        (item) => getCartKey(item.productId, item.variantId) === targetKey
      );

      let next: CartItem[];
      if (existingIndex >= 0) {
        const existingItem = current[existingIndex];
        const maxStock =
          chosenVariant?.stock ?? CART_LIMITS.maxQuantityPerVariant;
        const clampedQty = Math.min(
          CART_LIMITS.maxQuantityPerVariant,
          maxStock,
          existingItem.quantity + quantity
        );
        next = current.map((item, idx) =>
          idx === existingIndex ? { ...item, quantity: clampedQty } : item
        );
      } else {
        next = [
          ...current,
          {
            productId: product.id,
            variantId: chosenVariant?.id,
            size: chosenVariant?.size,
            color: chosenVariant?.color,
            slug: product.slug,
            name: product.name,
            brand: product.brand,
            price: product.price,
            originalPrice: product.originalPrice,
            image: product.image,
            imageAlt: product.imageAlt,
            quantity: Math.min(
              CART_LIMITS.maxQuantityPerVariant,
              Math.max(1, quantity)
            ),
          },
        ];
      }

      writeStoredCart(next);
      toast({
        variant: "success",
        title: "Added to bag",
        description: `${product.name}${
          chosenVariant ? ` (${chosenVariant.size})` : ""
        } added to your shopping bag.`,
      });
    },
    [dbConfigured, isAuthenticated, postAuthCart, toast]
  );

  const updateCartItemQuantity = React.useCallback(
    async (
      productId: string,
      variantId: string | undefined,
      quantity: number
    ) => {
      if (isAuthenticated && dbConfigured && variantId) {
        await postAuthCart({
          action: "update",
          variantId,
          quantity: Math.max(
            0,
            Math.min(CART_LIMITS.maxQuantityPerVariant, quantity)
          ),
          couponCode: readStoredCoupon() || null,
        });
        return;
      }

      const targetKey = getCartKey(productId, variantId);
      const current = readStoredCart();
      if (quantity <= 0) {
        writeStoredCart(
          current.filter(
            (item) => getCartKey(item.productId, item.variantId) !== targetKey
          )
        );
        return;
      }

      writeStoredCart(
        current.map((item) =>
          getCartKey(item.productId, item.variantId) === targetKey
            ? {
                ...item,
                quantity: Math.min(CART_LIMITS.maxQuantityPerVariant, quantity),
              }
            : item
        )
      );
    },
    [dbConfigured, isAuthenticated, postAuthCart]
  );

  const updateQuantity = React.useCallback(
    (cartKey: string, quantity: number) => {
      const [productId, rawVariant] = cartKey.split("::");
      const variantId = rawVariant === "default" ? undefined : rawVariant;
      void updateCartItemQuantity(productId, variantId, quantity);
    },
    [updateCartItemQuantity]
  );

  const removeCartItem = React.useCallback(
    async (productId: string, variantId: string | undefined) => {
      if (isAuthenticated && dbConfigured && variantId) {
        await postAuthCart({
          action: "remove",
          variantId,
          couponCode: readStoredCoupon() || null,
        });
        return;
      }

      const targetKey = getCartKey(productId, variantId);
      writeStoredCart(
        readStoredCart().filter(
          (item) => getCartKey(item.productId, item.variantId) !== targetKey
        )
      );
    },
    [dbConfigured, isAuthenticated, postAuthCart]
  );

  const removeFromCart = React.useCallback(
    (cartKey: string) => {
      const [productId, rawVariant] = cartKey.split("::");
      const variantId = rawVariant === "default" ? undefined : rawVariant;
      void removeCartItem(productId, variantId);
    },
    [removeCartItem]
  );

  const changeCartVariant = React.useCallback(
    async (productId: string, oldVariantId: string, newVariantId: string) => {
      if (oldVariantId === newVariantId) return;

      if (isAuthenticated && dbConfigured) {
        await postAuthCart({
          action: "changeVariant",
          productId,
          oldVariantId,
          newVariantId,
          couponCode: readStoredCoupon() || null,
        });
        return;
      }

      const current = readStoredCart();
      const oldIdx = current.findIndex(
        (item) =>
          item.productId === productId && item.variantId === oldVariantId
      );
      if (oldIdx < 0) return;

      const oldItem = current[oldIdx];
      const serverItem = serverQuote?.items.find(
        (item) =>
          item.productId === productId && item.variantId === oldVariantId
      );
      const nextVariant = serverItem?.availableVariants.find(
        (v) => v.id === newVariantId
      );

      const withoutOld = current.filter((_, idx) => idx !== oldIdx);
      const duplicateIdx = withoutOld.findIndex(
        (item) =>
          item.productId === productId && item.variantId === newVariantId
      );

      if (duplicateIdx >= 0) {
        const mergedQty = Math.min(
          CART_LIMITS.maxQuantityPerVariant,
          nextVariant?.stock ?? CART_LIMITS.maxQuantityPerVariant,
          withoutOld[duplicateIdx].quantity + oldItem.quantity
        );
        withoutOld[duplicateIdx] = {
          ...withoutOld[duplicateIdx],
          quantity: mergedQty,
        };
        writeStoredCart(withoutOld);
      } else {
        writeStoredCart([
          ...withoutOld,
          {
            ...oldItem,
            variantId: newVariantId,
            size: nextVariant?.size ?? oldItem.size,
            color: nextVariant?.color ?? oldItem.color,
            quantity: Math.min(
              oldItem.quantity,
              nextVariant?.stock ?? CART_LIMITS.maxQuantityPerVariant
            ),
          },
        ]);
      }
    },
    [dbConfigured, isAuthenticated, postAuthCart, serverQuote]
  );

  const clearCart = React.useCallback(async () => {
    writeStoredCoupon(null);
    if (isAuthenticated && dbConfigured) {
      await postAuthCart({ action: "clear" });
      return;
    }
    writeStoredCart([]);
  }, [dbConfigured, isAuthenticated, postAuthCart]);

  const applyCoupon = React.useCallback(
    async (rawCode: string) => {
      const cleaned = rawCode.trim().toUpperCase();
      if (!cleaned) return;
      writeStoredCoupon(cleaned);

      if (isAuthenticated && dbConfigured) {
        const updated = await postAuthCart({
          action: "quote",
          couponCode: cleaned,
        });
        if (updated?.appliedCoupon) {
          toast({
            variant: "success",
            title: `Coupon ${updated.appliedCoupon.code} applied`,
            description: updated.appliedCoupon.description,
          });
        }
      }
    },
    [dbConfigured, isAuthenticated, postAuthCart, toast]
  );

  const removeCoupon = React.useCallback(async () => {
    writeStoredCoupon(null);
    if (isAuthenticated && dbConfigured) {
      await postAuthCart({ action: "quote", couponCode: null });
    }
  }, [dbConfigured, isAuthenticated, postAuthCart]);

  const refreshCart = React.useCallback(
    async (shippingMethod: "standard" | "express" = "standard") => {
      if (isAuthenticated && dbConfigured) {
        await postAuthCart({
          action: "quote",
          couponCode: readStoredCoupon() || null,
          shippingMethod,
        });
      }
    },
    [dbConfigured, isAuthenticated, postAuthCart]
  );

  const toggleWishlist = React.useCallback(
    (product: ProductItem) => {
      if (isAuthenticated && dbConfigured) {
        setIsSyncingWishlist(true);
        void fetch("/api/wishlist", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "toggle", productId: product.id }),
        })
          .then(async (res) => {
            if (res.status === 503) {
              setDbConfigured(false);
              return;
            }
            const json = (await res.json()) as {
              saved?: boolean;
              productIds?: string[];
              products?: Product[];
              error?: string;
            };
            if (!res.ok) {
              toast({
                variant: "error",
                title: "Wishlist update failed",
                description: json.error ?? "Unable to update saved items.",
              });
              return;
            }
            setAuthWishlistIds(json.productIds ?? []);
            setAuthWishlistProducts(json.products ?? []);
            toast({
              variant: json.saved ? "success" : "info",
              title: json.saved ? "Saved to wishlist" : "Removed from wishlist",
              description: product.name,
            });
          })
          .finally(() => setIsSyncingWishlist(false));
        return;
      }

      const current = readStoredWishlist();
      const exists = current.includes(product.id);
      const next = exists
        ? current.filter((id) => id !== product.id)
        : [...current, product.id];
      writeStoredWishlist(next);
      toast({
        variant: exists ? "info" : "success",
        title: exists ? "Removed from wishlist" : "Saved to wishlist",
        description: product.name,
      });
    },
    [dbConfigured, isAuthenticated, toast]
  );

  const moveWishlistToCart = React.useCallback(
    async (product: ProductItem) => {
      if (isAuthenticated && dbConfigured) {
        setIsSyncingWishlist(true);
        try {
          const res = await fetch("/api/wishlist", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              action: "moveToCart",
              productId: product.id,
            }),
          });
          if (res.status === 503) {
            setDbConfigured(false);
            return;
          }
          const json = (await res.json()) as {
            productIds?: string[];
            products?: Product[];
            error?: string;
          };
          if (!res.ok) {
            toast({
              variant: "warning",
              title: "Cannot move to bag",
              description: json.error ?? "Item is currently unavailable.",
            });
            return;
          }
          setAuthWishlistIds(json.productIds ?? []);
          setAuthWishlistProducts(json.products ?? []);

          await postAuthCart({
            action: "quote",
            couponCode: readStoredCoupon() || null,
          });
          toast({
            variant: "success",
            title: "Moved to bag",
            description: `${product.name} moved from wishlist to shopping bag.`,
          });
          setIsBagOpen(true);
        } finally {
          setIsSyncingWishlist(false);
        }
        return;
      }

      addToCart(product, 1);
      writeStoredWishlist(
        readStoredWishlist().filter((id) => id !== product.id)
      );
      setIsBagOpen(true);
    },
    [addToCart, dbConfigured, isAuthenticated, postAuthCart, toast]
  );

  const isWishlisted = React.useCallback(
    (productId: string) => wishlistIds.includes(productId),
    [wishlistIds]
  );

  const value = React.useMemo<StorefrontContextValue>(
    () => ({
      cartItems,
      cartCount,
      cartSubtotal,
      quote,
      isSyncingCart,
      isSyncingWishlist,
      isAuthenticated,
      dbConfigured,
      appliedCouponCode: couponCode,
      wishlistIds,
      wishlistProducts: authWishlistProducts,
      wishlistCount,
      isBagOpen,
      openBag,
      closeBag,
      addToCart,
      updateQuantity,
      updateCartItemQuantity,
      removeFromCart,
      removeCartItem,
      changeCartVariant,
      clearCart,
      applyCoupon,
      removeCoupon,
      refreshCart,
      toggleWishlist,
      moveWishlistToCart,
      isWishlisted,
    }),
    [
      cartItems,
      cartCount,
      cartSubtotal,
      quote,
      isSyncingCart,
      isSyncingWishlist,
      isAuthenticated,
      dbConfigured,
      couponCode,
      wishlistIds,
      authWishlistProducts,
      wishlistCount,
      isBagOpen,
      openBag,
      closeBag,
      addToCart,
      updateQuantity,
      updateCartItemQuantity,
      removeFromCart,
      removeCartItem,
      changeCartVariant,
      clearCart,
      applyCoupon,
      removeCoupon,
      refreshCart,
      toggleWishlist,
      moveWishlistToCart,
      isWishlisted,
    ]
  );

  return (
    <StorefrontContext.Provider value={value}>
      <React.Suspense fallback={null}>
        <RoutePathnameWatcher onRouteChange={setRoutePathname} />
      </React.Suspense>
      {children}
      <CartDrawer
        open={isBagOpen}
        onClose={closeBag}
        quote={quote}
        isSyncing={isSyncingCart}
        isAuthenticated={isAuthenticated}
        dbConfigured={dbConfigured}
        onUpdateQuantity={(productId, variantId, quantity) =>
          void updateCartItemQuantity(productId, variantId, quantity)
        }
        onRemoveItem={(productId, variantId) =>
          void removeCartItem(productId, variantId)
        }
        onChangeVariant={(productId, oldVariantId, newVariantId) =>
          void changeCartVariant(productId, oldVariantId, newVariantId)
        }
        onClearCart={() => void clearCart()}
        onApplyCoupon={(code) => void applyCoupon(code)}
        onRemoveCoupon={() => void removeCoupon()}
      />
    </StorefrontContext.Provider>
  );
}

export function StorefrontProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <ToastProvider>
      <StorefrontStateProvider>{children}</StorefrontStateProvider>
    </ToastProvider>
  );
}

export function useStorefront() {
  const ctx = React.useContext(StorefrontContext);
  if (!ctx) {
    throw new Error("useStorefront must be used inside StorefrontProvider.");
  }
  return ctx;
}
