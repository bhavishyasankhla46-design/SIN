export type CurrencyCode = "INR";

export type UIVariantSize = "sm" | "md" | "lg";

export type ToastVariant = "success" | "error" | "warning" | "info";

export interface ToastMessage {
  id: string;
  title: string;
  description?: string;
  variant?: ToastVariant;
  durationMs?: number;
}

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

export interface SelectOption {
  label: string;
  value: string;
  disabled?: boolean;
}

export interface PriceData {
  amount: number;
  compareAtAmount?: number | null;
  currency?: CurrencyCode;
}

export type CategorySlug =
  | "fashion"
  | "electronics"
  | "home-kitchen"
  | "beauty"
  | "grocery-essentials"
  | "sports-fitness"
  | "books-stationery"
  | "toys-baby"
  | "jewellery"
  | "automotive"
  | "health-wellness"
  | "pet-supplies";

export type CollectionKey =
  | "new-arrivals"
  | "best-sellers"
  | "trending-now"
  | "exclusive-deals"
  | "premium-picks";

export interface Subcategory {
  id: string;
  slug: string;
  name: string;
  categorySlug: CategorySlug;
  description: string;
  href: string;
}

export interface Category {
  id: string;
  slug: CategorySlug;
  name: string;
  subtitle: string;
  description: string;
  image: string;
  imageAlt: string;
  href: string;
  subcategories: Subcategory[];
  isDemo: true;
}

export interface ProductImage {
  url: string;
  alt: string;
  width?: number;
  height?: number;
}

export interface ProductVariant {
  id: string;
  sku: string;
  size: string;
  color: string;
  colorHex?: string;
  stock: number;
}

export interface ProductSpecification {
  label: string;
  value: string;
}

export interface Product {
  id: string;
  slug: string;
  name: string;
  brand: string;
  categorySlug: CategorySlug;
  categoryName: string;
  subcategorySlug: string;
  subcategoryName: string;
  price: number;
  originalPrice?: number | null;
  rating: number;
  reviewCount: number;
  images: ProductImage[];
  /** Primary display image URL (derived/aligned with images[0].url) */
  image: string;
  /** Primary display image alt text */
  imageAlt: string;
  shortDescription: string;
  description: string;
  specifications: ProductSpecification[];
  variants: ProductVariant[];
  stock: number;
  inStock: boolean;
  badge?: string;
  collections: CollectionKey[];
  isTrending?: boolean;
  isDemo: true;
}

export interface Review {
  id: string;
  productId: string;
  productName: string;
  authorName: string;
  city: string;
  rating: number;
  title?: string;
  comment: string;
  dateLabel: string;
  isDemo: true;
}

export interface NavSubLink {
  label: string;
  href: string;
}

export interface MegaMenuFeatured {
  title: string;
  subtitle: string;
  href: string;
  image: string;
  imageAlt: string;
}

export interface NavCategory {
  label: string;
  slug: string;
  href: string;
  description: string;
  columns: {
    heading: string;
    links: NavSubLink[];
  }[];
  featured: MegaMenuFeatured;
}

export interface PromoBannerItem {
  id: string;
  eyebrow: string;
  title: string;
  description: string;
  ctaLabel: string;
  ctaHref: string;
  image: string;
  imageAlt: string;
  theme: "dark" | "light";
}

export interface CartItem {
  productId: string;
  variantId?: string;
  size?: string;
  color?: string;
  slug: string;
  name: string;
  brand: string;
  price: number;
  originalPrice?: number | null;
  image: string;
  imageAlt: string;
  quantity: number;
}

export type CartItemIssueCode =
  | "OUT_OF_STOCK"
  | "QUANTITY_ADJUSTED"
  | "PRICE_CHANGED"
  | "UNAVAILABLE";

export interface ValidatedCartItem extends CartItem {
  availableStock: number;
  gstRatePercent: number;
  hsnCode?: string | null;
  lineTotal: number;
  lineTaxAmount: number;
  availableVariants: ProductVariant[];
  issue?: {
    code: CartItemIssueCode;
    message: string;
    previousPrice?: number;
  };
}

export interface AppliedCouponSummary {
  code: string;
  description: string;
  discountType: "percent" | "fixed";
  discountValue: number;
  discountAmount: number;
}

export interface ServerCartQuote {
  items: ValidatedCartItem[];
  itemCount: number;
  payableItemCount: number;
  subtotal: number;
  discountAmount: number;
  shippingAmount: number;
  freeShippingThreshold: number;
  amountToFreeShipping: number;
  taxSummary: {
    totalTax: number;
    cgstEstimate: number;
    sgstEstimate: number;
    igstEstimate: number;
    label: string;
    disclaimer: string;
  };
  total: number;
  currency: CurrencyCode;
  appliedCoupon: AppliedCouponSummary | null;
  couponError?: string;
  notices: string[];
  hasBlockingIssues: boolean;
}

export interface NewsletterActionState {
  status: "idle" | "success" | "error";
  message: string;
  submittedEmail?: string;
}

export type UserRole = "customer" | "admin";

export interface UserProfile {
  id: string;
  email: string;
  fullName: string;
  phone: string;
  role: UserRole;
  preferredCurrency: CurrencyCode;
  preferredLocale: string;
  countryCode: string;
  emailVerified: boolean;
}

export interface UserAddress {
  id: string;
  userId: string;
  label: string;
  fullName: string;
  phone: string;
  line1: string;
  line2: string;
  landmark: string;
  city: string;
  state: string;
  postalCode: string;
  countryCode: string;
  gstin: string;
  isDefault: boolean;
}

export type ShippingMethodId = "standard" | "express";
export type PaymentMethodSelection = "razorpay" | "cod";
export type RazorpayInstrumentHint = "upi" | "card" | "netbanking";

export interface CheckoutConfigSnapshot {
  supabaseConfigured: boolean;
  razorpayConfigured: boolean;
  testModeOnly: true;
  liveKeyBlocked: boolean;
  razorpayKeyId: string | null;
  missingRazorpayVars: string[];
  missingSupabaseVars: string[];
  webhookConfigured: boolean;
  codEnabled: boolean;
  codMaxOrderValue: number | null;
  codInitialStatus: "confirmed" | "pending_payment";
}

export interface OrderItemRecord {
  id: string;
  productId: string;
  variantId: string;
  productName: string;
  brand: string;
  sku: string;
  size: string;
  color: string;
  hsnCode: string | null;
  taxRatePercent: number;
  taxAmount: number;
  unitPrice: number;
  quantity: number;
  lineTotal: number;
}

export interface PaymentAttemptRecord {
  id: string;
  provider: string;
  providerOrderId: string | null;
  providerPaymentId: string | null;
  amount: number;
  currency: string;
  status: "pending" | "authorized" | "captured" | "failed" | "refunded";
  method: string | null;
  createdAt: string;
}

export type OrderStatus =
  | "pending_payment"
  | "confirmed"
  | "processing"
  | "shipped"
  | "out_for_delivery"
  | "delivered"
  | "cancelled"
  | "returned"
  | "refunded";

export type CancelStatus = "none" | "requested" | "approved" | "rejected";

export interface OrderHistoryEntry {
  id: string;
  previousStatus: string | null;
  newStatus: string;
  actorRole: string;
  note: string | null;
  createdAt: string;
}

export interface ReturnRequestRecord {
  id: string;
  orderId: string;
  reason: string;
  status: "requested" | "approved" | "rejected" | "picked_up" | "refunded";
  refundAmount: number | null;
  adminNote: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface PromoBannerRecord {
  id: string;
  eyebrow: string;
  title: string;
  description: string;
  ctaLabel: string;
  ctaHref: string;
  image: string;
  imageAlt: string;
  theme: "dark" | "light";
  sortOrder: number;
  isActive: boolean;
  isDemo: boolean;
}

export interface OrderRecord {
  id: string;
  orderNumber: string;
  status: OrderStatus;
  paymentStatus: "pending" | "authorized" | "captured" | "failed" | "refunded";
  paymentMethod: PaymentMethodSelection;
  shippingMethod: ShippingMethodId;
  customerName: string;
  customerEmail: string;
  customerPhone: string;
  currency: CurrencyCode;
  subtotalAmount: number;
  discountAmount: number;
  shippingAmount: number;
  taxRatePercent: number;
  taxAmount: number;
  cgstAmount: number;
  sgstAmount: number;
  igstAmount: number;
  totalAmount: number;
  customerGstin: string | null;
  couponCode: string | null;
  stockDecremented: boolean;
  trackingNumber?: string | null;
  trackingCarrier?: string | null;
  deliveredAt?: string | null;
  cancelStatus?: CancelStatus;
  cancelReason?: string | null;
  cancelAdminNote?: string | null;
  shippingAddress: Record<string, string | undefined>;
  billingAddress: Record<string, string | undefined>;
  notes: string | null;
  createdAt: string;
  items: OrderItemRecord[];
  payments: PaymentAttemptRecord[];
  history?: OrderHistoryEntry[];
  returns?: ReturnRequestRecord[];
}

export interface FormActionState<TData = undefined> {
  status: "idle" | "success" | "error";
  message: string;
  fieldErrors?: Record<string, string>;
  data?: TData;
}

/** Backwards-compatible aliases used across Phase 1–3 storefront primitives */
export type CategoryItem = Category;
export type ProductItem = Product;
export type DemoReviewItem = Review;
