"use client";

import * as React from "react";
import { AlertCircle, CheckCircle2, Tag, X } from "lucide-react";
import { Button } from "@/components/ui";
import type { AppliedCouponSummary } from "@/types";

export interface CouponFormProps {
  appliedCoupon: AppliedCouponSummary | null;
  couponError?: string;
  isApplying?: boolean;
  onApply: (code: string) => void;
  onRemove: () => void;
}

export function CouponForm({
  appliedCoupon,
  couponError,
  isApplying = false,
  onApply,
  onRemove,
}: CouponFormProps) {
  const [codeDraft, setCodeDraft] = React.useState("");
  const [clientError, setClientError] = React.useState("");

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const cleaned = codeDraft.trim().toUpperCase();
    if (!cleaned) {
      setClientError("Enter a coupon code.");
      return;
    }
    setClientError("");
    onApply(cleaned);
  };

  const activeError = clientError || couponError || "";

  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.1em] text-charcoal">
          <Tag className="h-3.5 w-3.5 text-muted-brown" aria-hidden="true" />
          Promo / Coupon Code
        </span>
        {!appliedCoupon && (
          <button
            type="button"
            onClick={() => {
              setCodeDraft("VELZORA10");
              setClientError("");
              onApply("VELZORA10");
            }}
            className="cursor-pointer text-[11px] text-muted-brown underline underline-offset-4 hover:text-charcoal"
          >
            Try Demo: VELZORA10
          </button>
        )}
      </div>

      {appliedCoupon ? (
        <div className="flex items-center justify-between gap-2 rounded-editorial border border-success/30 bg-success-bg px-3 py-2.5 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <CheckCircle2
              className="h-4 w-4 shrink-0 text-success"
              aria-hidden="true"
            />
            <div className="min-w-0">
              <p className="font-semibold text-charcoal">
                {appliedCoupon.code} applied
              </p>
              <p className="truncate text-[11px] text-muted-brown">
                {appliedCoupon.description}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onRemove}
            aria-label={`Remove coupon ${appliedCoupon.code}`}
            className="inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-subtle text-charcoal hover:bg-pure-white/70"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="flex gap-2">
          <input
            type="text"
            value={codeDraft}
            onChange={(e) => {
              setCodeDraft(e.target.value.toUpperCase());
              if (clientError) setClientError("");
            }}
            placeholder="VELZORA10 or VELZORA500"
            aria-label="Coupon code"
            className="h-10 flex-1 rounded-editorial border border-beige bg-pure-white px-3 text-xs uppercase tracking-wider text-charcoal placeholder:normal-case placeholder:tracking-normal placeholder:text-muted-brown focus:border-charcoal focus:outline-none"
          />
          <Button
            type="submit"
            variant="secondary"
            size="sm"
            isLoading={isApplying}
            className="h-10"
          >
            Apply
          </Button>
        </form>
      )}

      {activeError && (
        <p role="alert" className="flex items-start gap-1.5 text-xs text-error">
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{activeError}</span>
        </p>
      )}
    </div>
  );
}
