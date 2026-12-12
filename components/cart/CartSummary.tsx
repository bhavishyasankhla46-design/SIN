"use client";

import * as React from "react";
import { Truck } from "lucide-react";
import { Badge } from "@/components/ui";
import { formatINR } from "@/lib/format";
import type { ServerCartQuote } from "@/types";

export interface CartSummaryProps {
  quote: ServerCartQuote;
  showTaxBreakdown?: boolean;
  serverVerified?: boolean;
}

export function CartSummary({
  quote,
  showTaxBreakdown = true,
  serverVerified = true,
}: CartSummaryProps) {
  const progressPercent = Math.min(
    100,
    Math.round(
      ((quote.subtotal - quote.discountAmount) /
        Math.max(1, quote.freeShippingThreshold)) *
        100
    )
  );

  return (
    <div className="flex flex-col gap-4">
      {/* Free Shipping Progress */}
      {quote.payableItemCount > 0 && (
        <div className="rounded-editorial border border-beige bg-warm-white p-3">
          <div className="flex items-center gap-2 text-xs text-charcoal">
            <Truck className="h-3.5 w-3.5 shrink-0 text-charcoal" aria-hidden="true" />
            {quote.amountToFreeShipping > 0 ? (
              <span>
                Add <strong>{formatINR(quote.amountToFreeShipping)}</strong> more
                for complimentary shipping
              </span>
            ) : (
              <span className="font-medium text-success">
                Complimentary shipping unlocked
              </span>
            )}
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-pill bg-beige">
            <div
              className="h-full rounded-pill bg-charcoal transition-all duration-300"
              style={{ width: `${Math.max(4, progressPercent)}%` }}
            />
          </div>
        </div>
      )}

      {/* Line Breakdown */}
      <dl className="flex flex-col gap-2.5 text-sm">
        <div className="flex items-center justify-between">
          <dt className="text-muted-brown">
            Subtotal ({quote.payableItemCount}{" "}
            {quote.payableItemCount === 1 ? "item" : "items"})
          </dt>
          <dd className="font-medium text-charcoal tabular-nums">
            {formatINR(quote.subtotal)}
          </dd>
        </div>

        {quote.discountAmount > 0 && quote.appliedCoupon && (
          <div className="flex items-center justify-between text-success">
            <dt>Coupon ({quote.appliedCoupon.code})</dt>
            <dd className="font-medium tabular-nums">
              −{formatINR(quote.discountAmount)}
            </dd>
          </div>
        )}

        <div className="flex items-center justify-between">
          <dt className="text-muted-brown">Shipping</dt>
          <dd className="font-medium text-charcoal tabular-nums">
            {quote.payableItemCount === 0
              ? "₹0"
              : quote.shippingAmount === 0
                ? "Free"
                : formatINR(quote.shippingAmount)}
          </dd>
        </div>

        {showTaxBreakdown && quote.payableItemCount > 0 && (
          <div className="rounded-editorial border border-beige/70 bg-warm-white/70 p-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium text-charcoal">
                {quote.taxSummary.label}
              </span>
              <span className="font-medium text-charcoal tabular-nums">
                {formatINR(quote.taxSummary.totalTax, { showDecimals: true })}
              </span>
            </div>
            <p className="mt-1 text-[11px] text-muted-brown">
              Est. CGST {formatINR(quote.taxSummary.cgstEstimate, { showDecimals: true })}{" "}
              + SGST {formatINR(quote.taxSummary.sgstEstimate, { showDecimals: true })}{" "}
              (or IGST {formatINR(quote.taxSummary.igstEstimate, { showDecimals: true })}){" "}
              · {quote.taxSummary.disclaimer}
            </p>
          </div>
        )}

        <div className="flex items-center justify-between border-t border-beige pt-3 text-base font-semibold text-charcoal">
          <dt className="flex items-center gap-2">
            <span>Total</span>
            <Badge variant={serverVerified ? "outline" : "warning"} size="sm">
              {serverVerified ? "Server Verified" : "Local Estimate (Unverified)"}
            </Badge>
          </dt>
          <dd className="text-lg tabular-nums">{formatINR(quote.total)}</dd>
        </div>
      </dl>
    </div>
  );
}
