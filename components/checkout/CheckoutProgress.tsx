"use client";

import * as React from "react";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

export const CHECKOUT_STEPS = [
  { number: 1, title: "Customer Info", shortTitle: "Customer" },
  { number: 2, title: "Delivery Address", shortTitle: "Address" },
  { number: 3, title: "Shipping Method", shortTitle: "Shipping" },
  { number: 4, title: "Order Summary", shortTitle: "Summary" },
  { number: 5, title: "Payment", shortTitle: "Payment" },
  { number: 6, title: "Confirmation", shortTitle: "Confirmed" },
] as const;

export interface CheckoutProgressProps {
  activeStep: 1 | 2 | 3 | 4 | 5 | 6;
  maxReachedStep?: number;
  onStepSelect?: (step: 1 | 2 | 3 | 4 | 5) => void;
}

export function CheckoutProgress({
  activeStep,
  maxReachedStep = activeStep,
  onStepSelect,
}: CheckoutProgressProps) {
  return (
    <nav aria-label="Checkout progress" className="w-full">
      <ol className="grid grid-cols-3 gap-2 sm:grid-cols-6 sm:gap-3">
        {CHECKOUT_STEPS.map((step) => {
          const isCurrent = step.number === activeStep;
          const isCompleted = step.number < activeStep;
          const canNavigate =
            Boolean(onStepSelect) &&
            step.number <= maxReachedStep &&
            step.number < 6 &&
            activeStep < 6;

          const inner = (
            <div
              className={cn(
                "flex items-center gap-2 rounded-editorial border px-2.5 py-2 text-left transition-colors sm:px-3",
                isCurrent
                  ? "border-charcoal bg-charcoal text-warm-white"
                  : isCompleted
                    ? "border-charcoal/40 bg-pure-white text-charcoal"
                    : "border-beige bg-pure-white/60 text-muted-brown"
              )}
            >
              <span
                className={cn(
                  "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold",
                  isCurrent
                    ? "bg-warm-white text-charcoal"
                    : isCompleted
                      ? "bg-charcoal text-warm-white"
                      : "border border-beige text-muted-brown"
                )}
              >
                {isCompleted ? (
                  <Check className="h-3 w-3" aria-hidden="true" />
                ) : (
                  step.number
                )}
              </span>
              <div className="min-w-0">
                <p className="truncate text-[11px] font-medium uppercase tracking-[0.08em]">
                  <span className="sm:hidden">{step.shortTitle}</span>
                  <span className="hidden sm:inline">{step.title}</span>
                </p>
              </div>
            </div>
          );

          return (
            <li key={step.number}>
              {canNavigate ? (
                <button
                  type="button"
                  onClick={() =>
                    onStepSelect?.(step.number as 1 | 2 | 3 | 4 | 5)
                  }
                  className="w-full cursor-pointer"
                >
                  {inner}
                </button>
              ) : (
                inner
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
