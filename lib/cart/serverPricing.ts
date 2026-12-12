import "server-only";

import {
  calculateShippingFee,
  CART_LIMITS,
  SHIPPING_CONFIG,
  TAX_CONFIG,
} from "@/lib/config/commerce";
import { formatINR } from "@/lib/format";
import { SupabaseConfigError } from "@/lib/supabase/env";
import { createSupabasePublicServerClient } from "@/lib/supabase/server";
import type {
  AppliedCouponSummary,
  ProductVariant,
  ServerCartQuote,
  ShippingMethodId,
  ValidatedCartItem,
} from "@/types";

export interface RawCartLineInput {
  productId?: string;
  variantId?: string;
  quantity: number;
  expectedPrice?: number;
}

interface DbCouponRow {
  id: string;
  code: string;
  description: string | null;
  discount_type: "percent" | "fixed";
  discount_value: number | string;
  min_order_amount: number | string;
  max_discount_amount: number | string | null;
  usage_limit: number | null;
  used_count: number;
  starts_at: string | null;
  expires_at: string | null;
  is_active: boolean;
}

interface DbVariantLookupRow {
  id: string;
  product_id: string;
  sku: string;
  size: string;
  color: string;
  color_hex: string | null;
  price_override: number | string | null;
  is_active: boolean;
  inventory: { quantity: number } | { quantity: number }[] | null;
}

interface DbProductLookupRow {
  id: string;
  slug: string;
  name: string;
  brand: string;
  price: number | string;
  original_price: number | string | null;
  hsn_code: string | null;
  gst_rate_percent: number | string;
  is_active: boolean;
  product_images:
    | { url: string; alt_text: string; sort_order: number }[]
    | null;
  product_variants: DbVariantLookupRow[] | null;
}

export async function evaluateCouponAgainstSubtotal(
  rawCode: string | null | undefined,
  subtotal: number
): Promise<{
  appliedCoupon: AppliedCouponSummary | null;
  couponError?: string;
}> {
  const code = rawCode?.trim().toUpperCase();
  if (!code) return { appliedCoupon: null };

  if (subtotal <= 0) {
    return {
      appliedCoupon: null,
      couponError: "Add in-stock items to your bag before applying a coupon.",
    };
  }

  const supabase = createSupabasePublicServerClient();
  const { data, error } = await supabase
    .from("coupons")
    .select(
      "id, code, description, discount_type, discount_value, min_order_amount, max_discount_amount, usage_limit, used_count, starts_at, expires_at, is_active"
    )
    .ilike("code", code)
    .maybeSingle();

  if (error) {
    throw new SupabaseConfigError(
      "SUPABASE_QUERY_FAILED",
      `Failed to validate coupon: ${error.message}`
    );
  }

  const coupon = data as DbCouponRow | null;
  if (!coupon || !coupon.is_active) {
    return {
      appliedCoupon: null,
      couponError: `Coupon “${code}” is invalid or inactive.`,
    };
  }

  const now = Date.now();
  if (coupon.starts_at && new Date(coupon.starts_at).getTime() > now) {
    return {
      appliedCoupon: null,
      couponError: `Coupon “${coupon.code}” is not active yet.`,
    };
  }

  if (coupon.expires_at && new Date(coupon.expires_at).getTime() <= now) {
    return {
      appliedCoupon: null,
      couponError: `Coupon “${coupon.code}” has expired.`,
    };
  }

  if (
    typeof coupon.usage_limit === "number" &&
    coupon.used_count >= coupon.usage_limit
  ) {
    return {
      appliedCoupon: null,
      couponError: `Coupon “${coupon.code}” has reached its maximum usage limit.`,
    };
  }

  const minOrder = Number(coupon.min_order_amount);
  if (subtotal < minOrder) {
    const shortfall = Math.ceil(minOrder - subtotal);
    return {
      appliedCoupon: null,
      couponError: `Add ${formatINR(shortfall)} more to apply “${coupon.code}” (minimum order ${formatINR(minOrder)}).`,
    };
  }

  const discountValue = Number(coupon.discount_value);
  let discountAmount =
    coupon.discount_type === "percent"
      ? Math.round((subtotal * discountValue) / 100)
      : Math.round(discountValue);

  if (coupon.max_discount_amount !== null) {
    discountAmount = Math.min(
      discountAmount,
      Number(coupon.max_discount_amount)
    );
  }
  discountAmount = Math.max(0, Math.min(discountAmount, subtotal));

  return {
    appliedCoupon: {
      code: coupon.code,
      description:
        coupon.description ??
        (coupon.discount_type === "percent"
          ? `${discountValue}% off`
          : `${formatINR(discountValue)} off`),
      discountType: coupon.discount_type,
      discountValue,
      discountAmount,
    },
  };
}

/**
 * Re-fetches authoritative prices, variant stock, and coupon validity from Supabase Postgres.
 * Never trusts client-supplied prices, discounts, shipping, or totals.
 */
export async function computeServerCartQuote(
  rawLines: RawCartLineInput[],
  couponCode?: string | null,
  shippingMethod: ShippingMethodId = "standard"
): Promise<ServerCartQuote> {
  if (rawLines.length === 0) {
    return {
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
      currency: "INR",
      appliedCoupon: null,
      notices: [],
      hasBlockingIssues: false,
    };
  }

  const supabase = createSupabasePublicServerClient();

  const variantIds = Array.from(
    new Set(rawLines.map((l) => l.variantId).filter((v): v is string => Boolean(v)))
  );
  const productIds = Array.from(
    new Set(rawLines.map((l) => l.productId).filter((p): p is string => Boolean(p)))
  );

  // Lookup product IDs from variants if needed, then fetch full products + variants + inventory
  let resolvedProductIds = [...productIds];
  if (variantIds.length > 0) {
    const { data: varRows, error: varErr } = await supabase
      .from("product_variants")
      .select("id, product_id")
      .in("id", variantIds);

    if (varErr) {
      throw new SupabaseConfigError(
        "SUPABASE_QUERY_FAILED",
        `Failed to look up cart variants: ${varErr.message}`
      );
    }

    for (const row of varRows ?? []) {
      if (!resolvedProductIds.includes(row.product_id)) {
        resolvedProductIds.push(row.product_id);
      }
    }
  }

  resolvedProductIds = Array.from(new Set(resolvedProductIds));

  const { data: productRows, error: prodErr } =
    resolvedProductIds.length > 0
      ? await supabase
          .from("products")
          .select(
            `
            id, slug, name, brand, price, original_price, hsn_code, gst_rate_percent, is_active,
            product_images ( url, alt_text, sort_order ),
            product_variants (
              id, product_id, sku, size, color, color_hex, price_override, is_active,
              inventory ( quantity )
            )
          `
          )
          .in("id", resolvedProductIds)
      : { data: [], error: null };

  if (prodErr) {
    throw new SupabaseConfigError(
      "SUPABASE_QUERY_FAILED",
      `Failed to validate cart products: ${prodErr.message}`
    );
  }

  const productsList = (productRows ?? []) as unknown as DbProductLookupRow[];
  const productById = new Map<string, DbProductLookupRow>(
    productsList.map((p) => [p.id, p])
  );
  const variantToProduct = new Map<
    string,
    { product: DbProductLookupRow; variant: DbVariantLookupRow }
  >();

  for (const prod of productsList) {
    for (const v of prod.product_variants ?? []) {
      variantToProduct.set(v.id, { product: prod, variant: v });
    }
  }

  const notices: string[] = [];
  const validatedItems: ValidatedCartItem[] = [];
  let subtotal = 0;
  let totalTax = 0;
  let totalUnits = 0;
  let payableUnits = 0;
  let hasBlockingIssues = false;

  for (const line of rawLines) {
    const matchByVariant = line.variantId
      ? variantToProduct.get(line.variantId)
      : undefined;
    const product =
      matchByVariant?.product ??
      (line.productId ? productById.get(line.productId) : undefined);

    if (!product || !product.is_active) {
      hasBlockingIssues = true;
      notices.push("An item in your bag is no longer available.");
      continue;
    }

    const availableVariants: ProductVariant[] = (product.product_variants ?? [])
      .filter((v) => v.is_active)
      .map((v) => {
        const inv = Array.isArray(v.inventory) ? v.inventory[0] : v.inventory;
        return {
          id: v.id,
          sku: v.sku,
          size: v.size,
          color: v.color,
          colorHex: v.color_hex ?? undefined,
          stock: inv?.quantity ?? 0,
        };
      });

    const chosenVariantRow =
      matchByVariant?.variant ??
      (product.product_variants ?? []).find((v) => v.is_active);

    if (!chosenVariantRow || !chosenVariantRow.is_active) {
      hasBlockingIssues = true;
      notices.push(`${product.name} option is currently unavailable.`);
      continue;
    }

    const invRecord = Array.isArray(chosenVariantRow.inventory)
      ? chosenVariantRow.inventory[0]
      : chosenVariantRow.inventory;
    const availableStock = Math.max(0, invRecord?.quantity ?? 0);

    const authoritativePrice = Number(
      chosenVariantRow.price_override ?? product.price
    );
    const originalPrice =
      product.original_price !== null ? Number(product.original_price) : null;
    const gstRate = Number(product.gst_rate_percent ?? 12);

    const sortedImgs = [...(product.product_images ?? [])].sort(
      (a, b) => a.sort_order - b.sort_order
    );
    const primaryImg = sortedImgs[0] ?? {
      url: "/images/editorial/hero.jpg",
      alt_text: product.name,
    };

    const requestedQty = Math.max(
      1,
      Math.min(CART_LIMITS.maxQuantityPerVariant, Math.floor(line.quantity || 1))
    );

    let effectiveQty = requestedQty;
    let issue: ValidatedCartItem["issue"] | undefined;

    if (availableStock <= 0) {
      effectiveQty = 0;
      hasBlockingIssues = true;
      issue = {
        code: "OUT_OF_STOCK",
        message: `${product.name} (${chosenVariantRow.color}, ${chosenVariantRow.size}) is currently out of stock.`,
      };
      notices.push(issue.message);
    } else if (requestedQty > availableStock) {
      effectiveQty = availableStock;
      issue = {
        code: "QUANTITY_ADJUSTED",
        message: `Only ${availableStock} left for ${product.name} (${chosenVariantRow.size}). Quantity adjusted.`,
      };
      notices.push(issue.message);
    } else if (
      typeof line.expectedPrice === "number" &&
      Math.abs(line.expectedPrice - authoritativePrice) > 0.01
    ) {
      issue = {
        code: "PRICE_CHANGED",
        previousPrice: line.expectedPrice,
        message: `Price for ${product.name} updated from ${formatINR(line.expectedPrice)} to ${formatINR(authoritativePrice)}.`,
      };
      notices.push(issue.message);
    }

    const lineTotal =
      effectiveQty > 0 ? Math.round(authoritativePrice * effectiveQty) : 0;
    const lineTaxAmount =
      lineTotal > 0
        ? Math.round((lineTotal - lineTotal / (1 + gstRate / 100)) * 100) / 100
        : 0;

    if (effectiveQty > 0) {
      subtotal += lineTotal;
      totalTax += lineTaxAmount;
      payableUnits += effectiveQty;
    }
    totalUnits += effectiveQty > 0 ? effectiveQty : requestedQty;

    validatedItems.push({
      productId: product.id,
      variantId: chosenVariantRow.id,
      size: chosenVariantRow.size,
      color: chosenVariantRow.color,
      slug: product.slug,
      name: product.name,
      brand: product.brand,
      price: authoritativePrice,
      originalPrice,
      image: primaryImg.url,
      imageAlt: primaryImg.alt_text,
      quantity: effectiveQty > 0 ? effectiveQty : requestedQty,
      availableStock,
      gstRatePercent: gstRate,
      hsnCode: product.hsn_code,
      lineTotal,
      lineTaxAmount,
      availableVariants,
      issue,
    });
  }

  const { appliedCoupon, couponError } = await evaluateCouponAgainstSubtotal(
    couponCode,
    subtotal
  );

  const discountAmount = appliedCoupon?.discountAmount ?? 0;
  const netMerchandise = Math.max(0, subtotal - discountAmount);
  const shippingAmount = calculateShippingFee(netMerchandise, shippingMethod);
  const amountToFreeShipping =
    shippingMethod === "standard" &&
    netMerchandise > 0 &&
    netMerchandise < SHIPPING_CONFIG.freeShippingThreshold
      ? SHIPPING_CONFIG.freeShippingThreshold - netMerchandise
      : 0;

  const roundedTotalTax = Math.round(totalTax * 100) / 100;
  const cgstEstimate = Math.round((roundedTotalTax / 2) * 100) / 100;
  const sgstEstimate =
    Math.round((roundedTotalTax - cgstEstimate) * 100) / 100;

  const total = Math.max(0, netMerchandise + shippingAmount);

  return {
    items: validatedItems,
    itemCount: totalUnits,
    payableItemCount: payableUnits,
    subtotal,
    discountAmount,
    shippingAmount,
    freeShippingThreshold: SHIPPING_CONFIG.freeShippingThreshold,
    amountToFreeShipping,
    taxSummary: {
      totalTax: roundedTotalTax,
      cgstEstimate,
      sgstEstimate,
      igstEstimate: roundedTotalTax,
      label: TAX_CONFIG.placeholderLabel,
      disclaimer: TAX_CONFIG.disclaimer,
    },
    total,
    currency: "INR",
    appliedCoupon,
    couponError,
    notices: Array.from(new Set(notices)),
    hasBlockingIssues,
  };
}
