"use client";

import * as React from "react";
import type { Product } from "@/types";
import { ProductCard } from "./ProductCard";

const RECENTLY_VIEWED_KEY = "velzora_recently_viewed_v1";
const EMPTY_IDS: string[] = [];
const listeners = new Set<() => void>();
let cachedRaw: string | null = null;
let cachedIds: string[] = EMPTY_IDS;

function readRecentlyViewed(): string[] {
  if (typeof window === "undefined") return EMPTY_IDS;
  try {
    const raw = window.localStorage.getItem(RECENTLY_VIEWED_KEY);
    if (raw === cachedRaw) return cachedIds;
    cachedRaw = raw;
    if (!raw) {
      cachedIds = EMPTY_IDS;
      return EMPTY_IDS;
    }
    const parsed = JSON.parse(raw) as unknown;
    cachedIds = Array.isArray(parsed)
      ? parsed.filter((id): id is string => typeof id === "string")
      : EMPTY_IDS;
    return cachedIds;
  } catch {
    return EMPTY_IDS;
  }
}

function recordRecentlyViewed(productId: string) {
  if (typeof window === "undefined") return;
  const current = readRecentlyViewed();
  const next = [productId, ...current.filter((id) => id !== productId)].slice(
    0,
    8
  );
  try {
    const serialized = JSON.stringify(next);
    cachedRaw = serialized;
    cachedIds = next;
    window.localStorage.setItem(RECENTLY_VIEWED_KEY, serialized);
  } catch {
    // Ignore storage quota issues
  }
  listeners.forEach((listener) => listener());
}

function subscribeRecentlyViewed(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function RecentlyViewedSection({
  currentProductId,
}: {
  currentProductId: string;
}) {
  React.useEffect(() => {
    recordRecentlyViewed(currentProductId);
  }, [currentProductId]);

  const recentIds = React.useSyncExternalStore(
    subscribeRecentlyViewed,
    readRecentlyViewed,
    () => EMPTY_IDS
  );

  const otherIds = React.useMemo(
    () => recentIds.filter((id) => id !== currentProductId).slice(0, 4),
    [recentIds, currentProductId]
  );

  const [recentProducts, setRecentProducts] = React.useState<Product[]>([]);

  React.useEffect(() => {
    if (otherIds.length === 0) return;
    const controller = new AbortController();
    fetch(`/api/catalog/by-ids?ids=${encodeURIComponent(otherIds.join(","))}`, {
      signal: controller.signal,
    })
      .then((res) => res.json())
      .then((data: { configured?: boolean; products?: Product[] }) => {
        if (data.configured && Array.isArray(data.products)) {
          setRecentProducts(data.products);
        }
      })
      .catch(() => {
        // Ignore abort/offline errors
      });
    return () => controller.abort();
  }, [otherIds]);

  if (otherIds.length === 0 || recentProducts.length === 0) return null;

  return (
    <section
      aria-labelledby="recently-viewed-heading"
      className="mt-16 border-t border-beige pt-12"
    >
      <div className="mb-6">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
          Saved Locally
        </p>
        <h2
          id="recently-viewed-heading"
          className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl"
        >
          Recently Viewed
        </h2>
      </div>

      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {recentProducts.map((product) => (
          <ProductCard key={product.id} product={product} />
        ))}
      </div>
    </section>
  );
}
