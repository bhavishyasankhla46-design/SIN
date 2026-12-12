import * as React from "react";
import { cn } from "@/lib/utils";
import { VelzoraSymbol } from "./VelzoraSymbol";

export interface VelzoraLogoProps {
  /** Include the geometric brand symbol alongside the SVG wordmark */
  withSymbol?: boolean;
  /** Include the brand tagline underneath */
  withTagline?: boolean;
  /** Size preset for the wordmark */
  size?: "sm" | "md" | "lg";
  /** Color tone for light or dark surfaces */
  tone?: "dark" | "light" | "inherit";
  className?: string;
}

const WORDMARK_DIMENSIONS = {
  sm: { width: 118, height: 18, symbol: 22 },
  md: { width: 156, height: 24, symbol: 28 },
  lg: { width: 212, height: 32, symbol: 36 },
} as const;

/**
 * Custom SVG VELZORA wordmark logo with optional brand symbol and editorial tagline.
 */
export function VelzoraLogo({
  withSymbol = false,
  withTagline = false,
  size = "md",
  tone = "inherit",
  className,
}: VelzoraLogoProps) {
  const dims = WORDMARK_DIMENSIONS[size];
  const toneClass =
    tone === "dark"
      ? "text-charcoal"
      : tone === "light"
        ? "text-warm-white"
        : "text-current";

  return (
    <span className={cn("inline-flex flex-col items-start gap-1.5", toneClass, className)}>
      <span className="inline-flex items-center gap-3">
        {withSymbol && <VelzoraSymbol size={dims.symbol} />}
        <svg
          width={dims.width}
          height={dims.height}
          viewBox="0 0 236 36"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          role="img"
          aria-label="VELZORA"
          className="h-auto max-w-full shrink-0"
        >
          {/* V */}
          <path
            d="M4 6L15 30L26 6"
            stroke="currentColor"
            strokeWidth="2.35"
            strokeLinecap="square"
            strokeLinejoin="miter"
            strokeMiterlimit="4"
          />
          {/* E */}
          <path
            d="M58 6H40V30H58M40 18H54"
            stroke="currentColor"
            strokeWidth="2.35"
            strokeLinecap="square"
            strokeLinejoin="miter"
          />
          {/* L */}
          <path
            d="M72 6V30H89"
            stroke="currentColor"
            strokeWidth="2.35"
            strokeLinecap="square"
            strokeLinejoin="miter"
          />
          {/* Z */}
          <path
            d="M102 6H122L102 30H122"
            stroke="currentColor"
            strokeWidth="2.35"
            strokeLinecap="square"
            strokeLinejoin="miter"
            strokeMiterlimit="4"
          />
          {/* O */}
          <path
            d="M148 6C141.373 6 136 11.3726 136 18C136 24.6274 141.373 30 148 30C154.627 30 160 24.6274 160 18C160 11.3726 154.627 6 148 6Z"
            stroke="currentColor"
            strokeWidth="2.35"
          />
          {/* R */}
          <path
            d="M174 30V6H186C189.866 6 193 9.13401 193 13C193 16.866 189.866 20 186 20H174M183.5 20L195 30"
            stroke="currentColor"
            strokeWidth="2.35"
            strokeLinecap="square"
            strokeLinejoin="miter"
          />
          {/* A */}
          <path
            d="M208 30L220 6L232 30M212.5 21.5H227.5"
            stroke="currentColor"
            strokeWidth="2.35"
            strokeLinecap="square"
            strokeLinejoin="miter"
            strokeMiterlimit="4"
          />
        </svg>
      </span>
      {withTagline && (
        <span className="font-sans text-[10px] font-medium uppercase tracking-[0.22em] opacity-75">
          Everything You Love. All in One Place.
        </span>
      )}
    </span>
  );
}
