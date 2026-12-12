export const SHIPPING_CONFIG = {
  currency: "INR" as const,
  freeShippingThreshold: 2999,
  flatShippingFee: 149,
  expressShippingFee: 249,
} as const;

export const SHIPPING_METHODS = [
  {
    id: "standard" as const,
    name: "Standard Courier",
    etaLabel: "3–6 business days across India",
    description:
      "Insured surface & air dispatch. Complimentary on orders ₹2,999+.",
    flatFee: SHIPPING_CONFIG.flatShippingFee,
    freeThreshold: SHIPPING_CONFIG.freeShippingThreshold,
  },
  {
    id: "express" as const,
    name: "Express Air Delivery",
    etaLabel: "1–2 business days (Metro & Tier-1)",
    description:
      "Priority air courier with end-to-end tracking updates.",
    flatFee: SHIPPING_CONFIG.expressShippingFee,
    freeThreshold: null as number | null,
  },
] as const;

export const COD_CONFIG = {
  enabled: process.env.NEXT_PUBLIC_ENABLE_COD !== "false",
  maxOrderValue: 15000,
  initialOrderStatus: "confirmed" as "confirmed" | "pending_payment",
  displayPaymentStatus: "COD - unpaid" as const,
} as const;

export const TAX_CONFIG = {
  sellerOriginState: "Maharashtra",
  placeholderLabel: "Estimated GST (Included in INR MRP)",
  disclaimer:
    "Item-level HSN GST rates are computed as an estimate placeholder. Final tax invoice details apply at checkout.",
} as const;

export const ORDER_POLICY_CONFIG = {
  returnWindowDays: 7,
  cancellableStatuses: ["pending_payment", "confirmed", "processing"] as const,
} as const;

export const UPLOAD_CONFIG = {
  productImagesBucket: "product-images",
  maxFileSizeBytes: 5 * 1024 * 1024, // 5 MB
  allowedMimeTypes: ["image/jpeg", "image/png", "image/webp"] as const,
} as const;

export const CART_LIMITS = {
  maxQuantityPerVariant: 10,
} as const;

/**
 * Calculates shipping fee in INR based on net merchandise subtotal after discount
 * and the selected delivery method.
 */
export function calculateShippingFee(
  netMerchandiseTotal: number,
  shippingMethod: "standard" | "express" = "standard"
): number {
  if (netMerchandiseTotal <= 0) return 0;
  if (shippingMethod === "express") {
    return SHIPPING_CONFIG.expressShippingFee;
  }
  return netMerchandiseTotal >= SHIPPING_CONFIG.freeShippingThreshold
    ? 0
    : SHIPPING_CONFIG.flatShippingFee;
}
