export interface FormatINROptions {
  /** Whether to show paisa decimals (e.g. .00). Defaults to false for whole-rupee prices. */
  showDecimals?: boolean;
}

const wholeRupeeFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});

const decimalRupeeFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/**
 * Formats a numeric amount in Indian Rupees (₹) using the Indian numbering system (lakhs/crores).
 * Example: 124999 -> "₹1,24,999"
 */
export function formatINR(
  amount: number,
  options: FormatINROptions = {}
): string {
  if (!Number.isFinite(amount)) {
    return "₹0";
  }
  const hasFraction = Math.abs(amount % 1) > 0.001;
  const formatter =
    options.showDecimals || hasFraction
      ? decimalRupeeFormatter
      : wholeRupeeFormatter;

  return formatter.format(amount);
}

/**
 * Calculates integer discount percentage between selling price and MRP/compare-at price.
 * Returns 0 when no valid discount applies.
 */
export function calculateDiscountPercent(
  price: number,
  compareAtPrice?: number | null
): number {
  if (
    typeof compareAtPrice !== "number" ||
    !Number.isFinite(compareAtPrice) ||
    !Number.isFinite(price) ||
    compareAtPrice <= price ||
    compareAtPrice <= 0
  ) {
    return 0;
  }

  const rawPercent = ((compareAtPrice - price) / compareAtPrice) * 100;
  return Math.max(1, Math.round(rawPercent));
}
