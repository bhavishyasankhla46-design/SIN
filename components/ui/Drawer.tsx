"use client";

import * as React from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";
import type { UIVariantSize } from "@/types";

export interface DrawerProps {
  open: boolean;
  onClose: () => void;
  side?: "left" | "right";
  size?: UIVariantSize;
  title?: string;
  subtitle?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
  closeOnBackdropClick?: boolean;
  className?: string;
}

const DRAWER_SIZES: Record<UIVariantSize, string> = {
  sm: "max-w-xs",
  md: "max-w-md",
  lg: "max-w-xl",
};

const emptySubscribe = () => () => {};

export function Drawer({
  open,
  onClose,
  side = "right",
  size = "md",
  title,
  subtitle,
  children,
  footer,
  closeOnBackdropClick = true,
  className,
}: DrawerProps) {
  const isHydrated = React.useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false
  );
  const titleId = React.useId();
  const panelRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    if (!open) return;

    const previousFocused = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    panelRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", handleKeyDown);
      previousFocused?.focus?.();
    };
  }, [open, onClose]);

  if (!open || !isHydrated) return null;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex"
      role="dialog"
      aria-modal="true"
      aria-labelledby={title ? titleId : undefined}
    >
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-charcoal/50 backdrop-blur-[2px] transition-opacity"
        onClick={closeOnBackdropClick ? onClose : undefined}
        aria-hidden="true"
      />

      {/* Panel */}
      <div
        ref={panelRef}
        tabIndex={-1}
        className={cn(
          "relative z-10 flex h-full w-full flex-col bg-warm-white text-charcoal shadow-drawer focus:outline-none",
          side === "right"
            ? "ml-auto border-l border-beige"
            : "mr-auto border-r border-beige",
          DRAWER_SIZES[size],
          className
        )}
      >
        <div className="flex items-start justify-between gap-4 border-b border-beige bg-pure-white px-6 py-5">
          <div className="flex flex-col gap-0.5">
            {title && (
              <h2
                id={titleId}
                className="font-display text-2xl font-medium tracking-tight text-charcoal"
              >
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="text-xs uppercase tracking-[0.1em] text-muted-brown">
                {subtitle}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="inline-flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-editorial text-muted-brown transition-colors hover:bg-beige/40 hover:text-charcoal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-charcoal"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>

        {footer && (
          <div className="border-t border-beige bg-pure-white px-6 py-4">
            {footer}
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}
