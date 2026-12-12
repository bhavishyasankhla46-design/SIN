"use client";

import * as React from "react";
import { ChevronLeft, ChevronRight, Pause, Play } from "lucide-react";
import Link from "next/link";

export interface AnnouncementMessage {
  id: string;
  text: string;
  href?: string;
}

const DEFAULT_ANNOUNCEMENTS: AnnouncementMessage[] = [
  { id: "welcome", text: "Welcome to VELZORA", href: "/shop" },
  {
    id: "shipping",
    text: "Free shipping on eligible orders",
    href: "/policies#shipping",
  },
  {
    id: "deals",
    text: "Exclusive shopping deals",
    href: "/shop?collection=exclusive-deals",
  },
  {
    id: "collections",
    text: "New collections available",
    href: "/shop?collection=new-arrivals",
  },
];

export interface AnnouncementBarProps {
  messages?: AnnouncementMessage[];
  intervalMs?: number;
}

export function AnnouncementBar({
  messages = DEFAULT_ANNOUNCEMENTS,
  intervalMs = 4500,
}: AnnouncementBarProps) {
  const [activeIndex, setActiveIndex] = React.useState(0);
  const [isPaused, setIsPaused] = React.useState(false);
  const [isInteracting, setIsInteracting] = React.useState(false);

  const count = messages.length;

  const goPrev = React.useCallback(() => {
    setActiveIndex((prev) => (prev - 1 + count) % count);
  }, [count]);

  const goNext = React.useCallback(() => {
    setActiveIndex((prev) => (prev + 1) % count);
  }, [count]);

  React.useEffect(() => {
    if (isPaused || isInteracting || count <= 1) return;
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      return;
    }

    const timer = setInterval(() => {
      setActiveIndex((prev) => (prev + 1) % count);
    }, intervalMs);

    return () => clearInterval(timer);
  }, [isPaused, isInteracting, count, intervalMs]);

  if (count === 0) return null;

  const current = messages[activeIndex] ?? messages[0];

  return (
    <div
      role="region"
      aria-label="Store announcements"
      onMouseEnter={() => setIsInteracting(true)}
      onMouseLeave={() => setIsInteracting(false)}
      onFocusCapture={() => setIsInteracting(true)}
      onBlurCapture={() => setIsInteracting(false)}
      className="bg-charcoal text-warm-white border-b border-warm-white/10"
    >
      <div className="mx-auto flex min-h-9 max-w-7xl items-center justify-between gap-2 px-3 py-1.5 sm:px-6 lg:px-8">
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={goPrev}
            aria-label="Previous announcement"
            className="inline-flex h-6 w-6 cursor-pointer items-center justify-center rounded-subtle text-beige transition-colors hover:bg-warm-white/10 hover:text-warm-white focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-warm-white"
          >
            <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={goNext}
            aria-label="Next announcement"
            className="inline-flex h-6 w-6 cursor-pointer items-center justify-center rounded-subtle text-beige transition-colors hover:bg-warm-white/10 hover:text-warm-white focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-warm-white"
          >
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>

        <p
          aria-live={isPaused ? "polite" : "off"}
          className="flex-1 truncate text-center text-[11px] font-medium uppercase tracking-[0.14em] text-warm-white sm:text-xs"
        >
          {current.href ? (
            <Link
              href={current.href}
              className="underline-offset-4 hover:underline focus-visible:outline-none focus-visible:underline"
            >
              {current.text}
            </Link>
          ) : (
            current.text
          )}
        </p>

        <div className="flex items-center gap-2">
          <span className="hidden text-[10px] tabular-nums text-beige/80 sm:inline">
            {activeIndex + 1}/{count}
          </span>
          <button
            type="button"
            onClick={() => setIsPaused((prev) => !prev)}
            aria-pressed={isPaused}
            aria-label={
              isPaused ? "Resume announcement rotation" : "Pause announcement rotation"
            }
            className="inline-flex h-6 w-6 cursor-pointer items-center justify-center rounded-subtle text-beige transition-colors hover:bg-warm-white/10 hover:text-warm-white focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-warm-white"
          >
            {isPaused ? (
              <Play className="h-3 w-3" aria-hidden="true" />
            ) : (
              <Pause className="h-3 w-3" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
