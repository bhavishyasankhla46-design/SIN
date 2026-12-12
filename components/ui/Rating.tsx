"use client";

import * as React from "react";
import { Star } from "lucide-react";
import { cn } from "@/lib/utils";
import type { UIVariantSize } from "@/types";

export interface RatingProps {
  /** Rating value from 0 to 5 */
  value: number;
  /** Maximum number of stars */
  max?: number;
  /** Optional number of reviews to display in parentheses */
  reviewCount?: number;
  /** Show numeric score next to stars */
  showValue?: boolean;
  /** Interactive rating selector callback */
  onChange?: (nextValue: number) => void;
  size?: UIVariantSize;
  className?: string;
  label?: string;
}

const STAR_SIZES: Record<UIVariantSize, string> = {
  sm: "h-3.5 w-3.5",
  md: "h-4 w-4",
  lg: "h-5 w-5",
};

export function Rating({
  value,
  max = 5,
  reviewCount,
  showValue = true,
  onChange,
  size = "md",
  className,
  label,
}: RatingProps) {
  const [hovered, setHovered] = React.useState<number | null>(null);
  const clamped = Math.max(0, Math.min(max, value));
  const activeValue = hovered ?? clamped;
  const isInteractive = typeof onChange === "function";

  return (
    <div
      className={cn("inline-flex items-center gap-2", className)}
      aria-label={
        label ?? `Rated ${clamped.toFixed(1)} out of ${max} stars`
      }
    >
      <div
        className="inline-flex items-center gap-0.5"
        role={isInteractive ? "radiogroup" : undefined}
      >
        {Array.from({ length: max }, (_, index) => {
          const starNumber = index + 1;
          const fillRatio = Math.max(0, Math.min(1, activeValue - index));
          const isFilled = fillRatio >= 0.75;
          const isHalf = fillRatio >= 0.25 && fillRatio < 0.75;

          const starNode = (
            <span className="relative inline-flex">
              <Star
                className={cn(
                  STAR_SIZES[size],
                  "text-beige fill-transparent transition-colors"
                )}
                strokeWidth={1.5}
                aria-hidden="true"
              />
              {(isFilled || isHalf) && (
                <span
                  className={cn(
                    "absolute inset-0 overflow-hidden",
                    isHalf ? "w-1/2" : "w-full"
                  )}
                >
                  <Star
                    className={cn(
                      STAR_SIZES[size],
                      "text-charcoal fill-charcoal transition-colors"
                    )}
                    strokeWidth={1.5}
                    aria-hidden="true"
                  />
                </span>
              )}
            </span>
          );

          if (isInteractive) {
            return (
              <button
                key={starNumber}
                type="button"
                role="radio"
                aria-checked={Math.round(clamped) === starNumber}
                aria-label={`Rate ${starNumber} star${starNumber > 1 ? "s" : ""}`}
                onMouseEnter={() => setHovered(starNumber)}
                onMouseLeave={() => setHovered(null)}
                onClick={() => onChange(starNumber)}
                className="cursor-pointer rounded-subtle p-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-charcoal"
              >
                {starNode}
              </button>
            );
          }

          return <span key={starNumber}>{starNode}</span>;
        })}
      </div>

      {(showValue || typeof reviewCount === "number") && (
        <span className="inline-flex items-center gap-1 text-xs text-muted-brown tabular-nums">
          {showValue && (
            <span className="font-medium text-charcoal">
              {clamped.toFixed(1)}
            </span>
          )}
          {typeof reviewCount === "number" && (
            <span>({reviewCount.toLocaleString("en-IN")})</span>
          )}
        </span>
      )}
    </div>
  );
}
