import * as React from "react";
import { cn } from "@/lib/utils";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?:
    | "default"
    | "charcoal"
    | "beige"
    | "outline"
    | "success"
    | "warning"
    | "error"
    | "demo";
  size?: "sm" | "md";
}

const BADGE_VARIANTS: Record<NonNullable<BadgeProps["variant"]>, string> = {
  default: "bg-beige-soft text-charcoal border-transparent",
  charcoal: "bg-charcoal text-warm-white border-charcoal",
  beige: "bg-beige text-charcoal border-transparent",
  outline: "bg-transparent text-charcoal border-beige",
  success: "bg-success-bg text-success border-success/20",
  warning: "bg-warning-bg text-warning border-warning/20",
  error: "bg-error-bg text-error border-error/20",
  demo: "bg-warm-white text-muted-brown border-beige border-dashed",
};

const BADGE_SIZES: Record<NonNullable<BadgeProps["size"]>, string> = {
  sm: "px-2 py-0.5 text-[10px]",
  md: "px-2.5 py-1 text-[11px]",
};

export function Badge({
  variant = "default",
  size = "sm",
  className,
  children,
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-subtle border font-medium uppercase tracking-[0.1em] leading-none whitespace-nowrap",
        BADGE_VARIANTS[variant],
        BADGE_SIZES[size],
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}
