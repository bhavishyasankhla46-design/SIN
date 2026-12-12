"use client";

import * as React from "react";
import { Check } from "lucide-react";
import {
  DISCOUNT_OPTIONS,
  PRICE_PRESETS,
  RATING_OPTIONS,
  type CatalogFilterFacets,
  type CatalogFilterState,
} from "@/lib/catalog/filters";
import { cn } from "@/lib/utils";
import type { Category } from "@/types";

export interface CatalogFilterPanelProps {
  state: CatalogFilterState;
  facets: CatalogFilterFacets;
  categories?: Category[];
  lockedCategorySlug?: string;
  onUpdate: (patch: Partial<CatalogFilterState>) => void;
  onResetAll: () => void;
}

function PriceRangeInputs({
  minPrice,
  maxPrice,
  onApply,
}: {
  minPrice?: number;
  maxPrice?: number;
  onApply: (min?: number, max?: number) => void;
}) {
  const [minDraft, setMinDraft] = React.useState(
    typeof minPrice === "number" ? String(minPrice) : ""
  );
  const [maxDraft, setMaxDraft] = React.useState(
    typeof maxPrice === "number" ? String(maxPrice) : ""
  );

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const min = minDraft.trim() ? Number(minDraft.trim()) : undefined;
    const max = maxDraft.trim() ? Number(maxDraft.trim()) : undefined;
    onApply(
      typeof min === "number" && Number.isFinite(min) && min >= 0
        ? min
        : undefined,
      typeof max === "number" && Number.isFinite(max) && max >= 0
        ? max
        : undefined
    );
  };

  return (
    <form onSubmit={handleSubmit} className="mt-3 flex items-center gap-2">
      <input
        type="number"
        min={0}
        value={minDraft}
        onChange={(e) => setMinDraft(e.target.value)}
        placeholder="Min ₹"
        aria-label="Minimum price in INR"
        className="h-9 w-full rounded-editorial border border-beige bg-pure-white px-2.5 text-xs text-charcoal placeholder:text-muted-brown focus:border-charcoal focus:outline-none"
      />
      <span className="text-muted-brown">–</span>
      <input
        type="number"
        min={0}
        value={maxDraft}
        onChange={(e) => setMaxDraft(e.target.value)}
        placeholder="Max ₹"
        aria-label="Maximum price in INR"
        className="h-9 w-full rounded-editorial border border-beige bg-pure-white px-2.5 text-xs text-charcoal placeholder:text-muted-brown focus:border-charcoal focus:outline-none"
      />
      <button
        type="submit"
        className="h-9 shrink-0 cursor-pointer rounded-editorial border border-charcoal bg-charcoal px-3 text-[11px] font-medium uppercase tracking-[0.08em] text-warm-white hover:bg-charcoal/90"
      >
        Go
      </button>
    </form>
  );
}

export function CatalogFilterPanel({
  state,
  facets,
  categories,
  lockedCategorySlug,
  onUpdate,
  onResetAll,
}: CatalogFilterPanelProps) {
  const toggleArrayValue = (list: string[], value: string): string[] =>
    list.includes(value)
      ? list.filter((item) => item !== value)
      : [...list, value];

  const priceKey = `${state.minPrice ?? ""}-${state.maxPrice ?? ""}`;

  return (
    <div className="flex flex-col divide-y divide-beige/70 text-sm">
      {/* Availability */}
      <div className="pb-4">
        <label className="flex cursor-pointer items-center justify-between gap-3">
          <span className="text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
            In Stock Only
          </span>
          <input
            type="checkbox"
            checked={state.inStockOnly}
            onChange={(event) => onUpdate({ inStockOnly: event.target.checked })}
            className="h-4 w-4 cursor-pointer accent-charcoal"
          />
        </label>
      </div>

      {/* Category (when not locked) */}
      {!lockedCategorySlug && categories && categories.length > 0 && (
        <div className="py-4">
          <p className="mb-2.5 text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
            Category
          </p>
          <div className="flex flex-col gap-1.5 max-h-48 overflow-y-auto pr-1">
            {categories.map((cat) => {
              const selected = state.category === cat.slug;
              return (
                <button
                  key={cat.slug}
                  type="button"
                  onClick={() =>
                    onUpdate({
                      category: selected ? "" : cat.slug,
                      subcategory: "",
                    })
                  }
                  className={cn(
                    "flex cursor-pointer items-center justify-between rounded-editorial px-2.5 py-1.5 text-left text-xs transition-colors",
                    selected
                      ? "bg-charcoal text-warm-white font-medium"
                      : "text-charcoal/85 hover:bg-beige/40"
                  )}
                >
                  <span>{cat.name}</span>
                  {selected && <Check className="h-3.5 w-3.5" aria-hidden="true" />}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Price Range */}
      <div className="py-4">
        <p className="mb-2.5 text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
          Price (INR ₹)
        </p>
        <div className="flex flex-wrap gap-1.5">
          {PRICE_PRESETS.map((preset) => {
            const active =
              state.minPrice === preset.min && state.maxPrice === preset.max;
            return (
              <button
                key={preset.label}
                type="button"
                onClick={() =>
                  onUpdate(
                    active
                      ? { minPrice: undefined, maxPrice: undefined }
                      : { minPrice: preset.min, maxPrice: preset.max }
                  )
                }
                className={cn(
                  "cursor-pointer rounded-editorial border px-2.5 py-1 text-[11px] transition-colors",
                  active
                    ? "border-charcoal bg-charcoal text-warm-white font-medium"
                    : "border-beige bg-pure-white text-charcoal hover:border-muted-brown"
                )}
              >
                {preset.label}
              </button>
            );
          })}
        </div>

        <PriceRangeInputs
          key={priceKey}
          minPrice={state.minPrice}
          maxPrice={state.maxPrice}
          onApply={(minPrice, maxPrice) => onUpdate({ minPrice, maxPrice })}
        />
      </div>

      {/* Brand */}
      {facets.brands.length > 0 && (
        <div className="py-4">
          <p className="mb-2.5 text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
            Brand
          </p>
          <div className="flex flex-col gap-1.5 max-h-44 overflow-y-auto pr-1">
            {facets.brands.map((brand) => {
              const checked = state.brands.includes(brand);
              return (
                <label
                  key={brand}
                  className="flex cursor-pointer items-center gap-2.5 rounded-subtle py-1 text-xs text-charcoal/90 hover:text-charcoal"
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() =>
                      onUpdate({ brands: toggleArrayValue(state.brands, brand) })
                    }
                    className="h-3.5 w-3.5 cursor-pointer accent-charcoal"
                  />
                  <span>{brand}</span>
                </label>
              );
            })}
          </div>
        </div>
      )}

      {/* Rating */}
      <div className="py-4">
        <p className="mb-2.5 text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
          Rating
        </p>
        <div className="flex flex-wrap gap-1.5">
          {RATING_OPTIONS.map((opt) => {
            const active = state.minRating === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() =>
                  onUpdate({ minRating: active ? undefined : opt.value })
                }
                className={cn(
                  "cursor-pointer rounded-editorial border px-2.5 py-1 text-[11px] transition-colors",
                  active
                    ? "border-charcoal bg-charcoal text-warm-white font-medium"
                    : "border-beige bg-pure-white text-charcoal hover:border-muted-brown"
                )}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Discount */}
      <div className="py-4">
        <p className="mb-2.5 text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
          Discount
        </p>
        <div className="flex flex-wrap gap-1.5">
          {DISCOUNT_OPTIONS.map((opt) => {
            const active = state.minDiscount === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() =>
                  onUpdate({ minDiscount: active ? undefined : opt.value })
                }
                className={cn(
                  "cursor-pointer rounded-editorial border px-2.5 py-1 text-[11px] transition-colors",
                  active
                    ? "border-charcoal bg-charcoal text-warm-white font-medium"
                    : "border-beige bg-pure-white text-charcoal hover:border-muted-brown"
                )}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Color */}
      {facets.colors.length > 0 && (
        <div className="py-4">
          <p className="mb-2.5 text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
            Color
          </p>
          <div className="flex flex-wrap gap-1.5 max-h-40 overflow-y-auto pr-1">
            {facets.colors.map((color) => {
              const active = state.colors.includes(color.name);
              return (
                <button
                  key={color.name}
                  type="button"
                  onClick={() =>
                    onUpdate({
                      colors: toggleArrayValue(state.colors, color.name),
                    })
                  }
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-1.5 rounded-editorial border px-2.5 py-1 text-[11px] transition-colors",
                    active
                      ? "border-charcoal bg-charcoal text-warm-white font-medium"
                      : "border-beige bg-pure-white text-charcoal hover:border-muted-brown"
                  )}
                >
                  {color.hex && (
                    <span
                      className="h-2.5 w-2.5 rounded-full border border-beige/80"
                      style={{ backgroundColor: color.hex }}
                      aria-hidden="true"
                    />
                  )}
                  <span>{color.name}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Size */}
      {facets.sizes.length > 0 && (
        <div className="py-4">
          <p className="mb-2.5 text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
            Size / Option
          </p>
          <div className="flex flex-wrap gap-1.5 max-h-40 overflow-y-auto pr-1">
            {facets.sizes.map((size) => {
              const active = state.sizes.includes(size);
              return (
                <button
                  key={size}
                  type="button"
                  onClick={() =>
                    onUpdate({ sizes: toggleArrayValue(state.sizes, size) })
                  }
                  className={cn(
                    "cursor-pointer rounded-editorial border px-2.5 py-1 text-[11px] transition-colors",
                    active
                      ? "border-charcoal bg-charcoal text-warm-white font-medium"
                      : "border-beige bg-pure-white text-charcoal hover:border-muted-brown"
                  )}
                >
                  {size}
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="pt-4">
        <button
          type="button"
          onClick={onResetAll}
          className="cursor-pointer text-xs font-medium uppercase tracking-[0.1em] text-muted-brown underline-offset-4 hover:text-charcoal hover:underline"
        >
          Clear All Filters
        </button>
      </div>
    </div>
  );
}
