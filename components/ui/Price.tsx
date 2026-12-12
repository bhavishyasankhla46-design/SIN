import * as React from "react";
import { calculateDiscountPercent, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { UIVariantSize } from "@/types";

export interface PriceProps {
  /** Selling price in INR */
  amount: number;
  /** Original MRP / compare-at price in INR */
  compareAtAmount?: number | null;
  /** Whether to show decimals when whole rupees */
  showDecimals?: boolean;
  /** Whether to show calculated discount percentage */
  showDiscount?: boolean;
  size?: UIVariantSize;
  className?: string;
}

const AMOUNT_CLASSES: Record<UIVariantSize, string> = {
  sm: "text-sm font-semibold",
  md: "text-base font-semibold",
  lg: "text-xl font-semibold",
};

const COMPARE_CLASSES: Record<UIVariantSize, string> = {
  sm: "text-xs",
  md: "text-sm",
  lg: "text-base",
};

export function Price({
  amount,
  compareAtAmount,
  showDecimals = false,
  showDiscount = true,
  size = "md",
  className,
}: PriceProps) {
  const discountPercent = calculateDiscountPercent(amount, compareAtAmount);
  const formattedCurrent = formatINR(amount, { showDecimals });
  const formattedCompare =
    typeof compareAtAmount === "number" && discountPercent > 0
      ? formatINR(compareAtAmount, { showDecimals })
      : null;

  return (
    <div
      className={cn(
        "inline-flex flex-wrap items-baseline gap-x-2.5 gap-y-1 tabular-nums",
        className
      )}
    >
      <span className={cn("text-charcoal tracking-tight", AMOUNT_CLASSES[size])}>
        {formattedCurrent}
      </span>

      {formattedCompare && (
        <span
          className={cn(
            "text-muted-brown line-through decoration-muted-brown/70",
            COMPARE_CLASSES[size]
          )}
        >
          <span className="sr-only">Original price </span>
          {formattedCompare}
        </span>
      )}

      {showDiscount && discountPercent > 0 && (
        <span className="rounded-subtle bg-error-bg px-1.5 py-0.5 text-[11px] font-medium uppercase tracking-[0.06em] text-error">
          {discountPercent}% OFF
        </span>
      )}
    </div>
  );
}
