import * as React from "react";
import { cn } from "@/lib/utils";

export interface VelzoraSymbolProps extends React.SVGProps<SVGSVGElement> {
  /** Visual variant of the brand mark */
  variant?: "outline" | "badge";
  /** Width and height in pixels */
  size?: number;
}

/**
 * Custom geometric VELZORA brand symbol: a faceted diamond frame housing an architectural V monogram.
 */
export function VelzoraSymbol({
  variant = "outline",
  size = 32,
  className,
  "aria-label": ariaLabel = "VELZORA emblem",
  ...props
}: VelzoraSymbolProps) {
  if (variant === "badge") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        role="img"
        aria-label={ariaLabel}
        className={cn("shrink-0", className)}
        {...props}
      >
        <rect width="40" height="40" rx="6" fill="#0B0908" />
        <path
          d="M20 5.5L34.5 20L20 34.5L5.5 20L20 5.5Z"
          stroke="#F7F5F1"
          strokeWidth="1.5"
          strokeLinejoin="miter"
        />
        <path
          d="M20 10.5V14.2"
          stroke="#D9D0C4"
          strokeWidth="1.5"
          strokeLinecap="square"
        />
        <path
          d="M13.5 15.5L20 27.5L26.5 15.5"
          stroke="#F7F5F1"
          strokeWidth="2"
          strokeLinecap="square"
          strokeLinejoin="miter"
        />
      </svg>
    );
  }

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label={ariaLabel}
      className={cn("shrink-0 text-current", className)}
      {...props}
    >
      <path
        d="M20 3.5L36.5 20L20 36.5L3.5 20L20 3.5Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="miter"
      />
      <path
        d="M20 9.5V13.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="square"
        opacity="0.7"
      />
      <path
        d="M13 15L20 28L27 15"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="square"
        strokeLinejoin="miter"
      />
    </svg>
  );
}
