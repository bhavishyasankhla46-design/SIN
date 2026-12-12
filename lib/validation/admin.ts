import { z } from "zod";

const slugRegex = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

export const adminProductSchema = z.object({
  id: z.string().uuid().optional(),
  name: z.string().trim().min(2, "Product name is required.").max(160),
  slug: z
    .string()
    .trim()
    .toLowerCase()
    .regex(slugRegex, "Slug must use lowercase letters, numbers, and hyphens."),
  brand: z.string().trim().min(1, "Brand is required.").max(80),
  categoryId: z.string().uuid("Select a main category."),
  subcategoryId: z
    .string()
    .trim()
    .optional()
    .transform((v) => (v ? v : null)),
  shortDescription: z.string().trim().min(10, "Short description must be >= 10 chars.").max(300),
  description: z.string().trim().min(20, "Full description must be >= 20 chars.").max(4000),
  price: z.coerce.number().positive("Price must be greater than 0."),
  originalPrice: z.preprocess(
    (v) => (v === "" || v === null || v === undefined ? null : Number(v)),
    z.number().nonnegative().nullable()
  ),
  hsnCode: z.string().trim().max(16).optional().default(""),
  gstRatePercent: z.coerce.number().min(0).max(28).default(12),
  badge: z.string().trim().max(40).optional().default(""),
  collectionsCsv: z.string().trim().max(200).optional().default(""),
  isTrending: z.boolean().default(false),
  isActive: z.boolean().default(true),
  isDemo: z.boolean().default(true),
  imageUrl: z
    .string()
    .trim()
    .min(1, "Primary product image URL is required."),
  imageAlt: z.string().trim().min(3, "Image alt text is required.").max(200),
  sku: z.string().trim().min(2, "Initial SKU is required.").max(64).optional(),
  size: z.string().trim().min(1, "Variant size is required.").max(40).optional(),
  color: z.string().trim().min(1, "Variant color is required.").max(40).optional(),
  initialStock: z.coerce.number().int().min(0).max(100000).optional(),
});

export const adminVariantSchema = z.object({
  productId: z.string().uuid(),
  sku: z.string().trim().min(2, "SKU is required.").max(64),
  size: z.string().trim().min(1, "Size is required.").max(40),
  color: z.string().trim().min(1, "Color is required.").max(40),
  colorHex: z.string().trim().max(16).optional().default("#0B0908"),
  stock: z.coerce.number().int().min(0).max(100000),
});

export const adminCategorySchema = z.object({
  id: z.string().uuid().optional(),
  parentId: z
    .string()
    .trim()
    .optional()
    .transform((v) => (v ? v : null)),
  name: z.string().trim().min(2, "Category name is required.").max(100),
  slug: z
    .string()
    .trim()
    .toLowerCase()
    .regex(slugRegex, "Slug must use lowercase letters, numbers, and hyphens."),
  subtitle: z.string().trim().max(160).optional().default(""),
  description: z.string().trim().max(800).optional().default(""),
  imageUrl: z.string().trim().max(500).optional().default("/images/categories/fashion.jpg"),
  sortOrder: z.coerce.number().int().min(0).max(1000).default(0),
  isActive: z.boolean().default(true),
});

export const adminInventoryUpdateSchema = z.object({
  variantId: z.string().uuid(),
  quantity: z.coerce.number().int().min(0, "Stock cannot be negative.").max(100000),
  lowStockThreshold: z.coerce.number().int().min(0).max(1000).default(5),
});

export const adminOrderStatusUpdateSchema = z.object({
  orderId: z.string().uuid(),
  newStatus: z.enum([
    "pending_payment",
    "confirmed",
    "processing",
    "shipped",
    "out_for_delivery",
    "delivered",
    "cancelled",
    "returned",
    "refunded",
  ]),
  trackingNumber: z.string().trim().max(100).optional().default(""),
  trackingCarrier: z.string().trim().max(80).optional().default(""),
  note: z.string().trim().max(400).optional().default(""),
});

export const adminCancelDecisionSchema = z.object({
  orderId: z.string().uuid(),
  decision: z.enum(["approve", "reject"]),
  adminNote: z.string().trim().max(400).optional().default(""),
});

export const adminReturnDecisionSchema = z.object({
  returnId: z.string().uuid(),
  orderId: z.string().uuid(),
  status: z.enum(["approved", "rejected", "picked_up", "refunded"]),
  refundAmount: z.preprocess(
    (v) => (v === "" || v === null || v === undefined ? null : Number(v)),
    z.number().nonnegative().nullable()
  ),
  adminNote: z.string().trim().max(400).optional().default(""),
});

export const adminCouponSchema = z.object({
  id: z.string().uuid().optional(),
  code: z
    .string()
    .trim()
    .toUpperCase()
    .min(3, "Coupon code must be at least 3 characters.")
    .max(32)
    .regex(/^[A-Z0-9_-]+$/, "Code may contain letters, numbers, - and _ only."),
  description: z.string().trim().max(240).optional().default(""),
  discountType: z.enum(["percent", "fixed"]),
  discountValue: z.coerce.number().positive("Discount value must be greater than 0."),
  minOrderAmount: z.coerce.number().min(0).default(0),
  maxDiscountAmount: z.preprocess(
    (v) => (v === "" || v === null || v === undefined ? null : Number(v)),
    z.number().nonnegative().nullable()
  ),
  usageLimit: z.preprocess(
    (v) => (v === "" || v === null || v === undefined ? null : Number(v)),
    z.number().int().positive().nullable()
  ),
  startsAt: z.string().trim().optional().default(""),
  expiresAt: z.string().trim().optional().default(""),
  isActive: z.boolean().default(true),
});

export const adminBannerSchema = z.object({
  id: z.string().uuid().optional(),
  eyebrow: z.string().trim().min(2, "Eyebrow label is required.").max(80),
  title: z.string().trim().min(3, "Banner title is required.").max(120),
  description: z.string().trim().min(10, "Banner description is required.").max(400),
  ctaLabel: z.string().trim().min(2, "CTA label is required.").max(50),
  ctaHref: z
    .string()
    .trim()
    .min(1, "CTA path is required.")
    .refine((v) => v.startsWith("/"), "CTA href must be a site path starting with '/'."),
  imageUrl: z.string().trim().min(1, "Banner image URL is required."),
  imageAlt: z.string().trim().min(3, "Banner image alt text is required.").max(200),
  theme: z.enum(["dark", "light"]).default("dark"),
  sortOrder: z.coerce.number().int().min(0).max(100).default(0),
  isActive: z.boolean().default(true),
  isDemo: z.boolean().default(true),
});
