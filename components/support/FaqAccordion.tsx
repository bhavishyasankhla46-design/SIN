"use client";

import * as React from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface FaqEntry {
  id: string;
  category: "Shipping & Delivery" | "Payments & Pricing" | "Returns & Cancellations" | "Account & Admin";
  question: string;
  answer: string;
}

const FAQ_CATEGORIES = [
  "All",
  "Shipping & Delivery",
  "Payments & Pricing",
  "Returns & Cancellations",
  "Account & Admin",
] as const;

export function FaqAccordion({ items }: { items: FaqEntry[] }) {
  const [selectedCategory, setSelectedCategory] =
    React.useState<(typeof FAQ_CATEGORIES)[number]>("All");
  const [openId, setOpenId] = React.useState<string | null>(
    items[0]?.id ?? null
  );

  const visible =
    selectedCategory === "All"
      ? items
      : items.filter((item) => item.category === selectedCategory);

  return (
    <div className="flex flex-col gap-6">
      <div
        role="tablist"
        aria-label="Filter FAQ topics"
        className="flex flex-wrap gap-2"
      >
        {FAQ_CATEGORIES.map((category) => {
          const active = selectedCategory === category;
          return (
            <button
              key={category}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSelectedCategory(category)}
              className={cn(
                "cursor-pointer rounded-pill border px-4 py-1.5 text-xs font-medium uppercase tracking-[0.08em] transition-colors",
                active
                  ? "border-charcoal bg-charcoal text-warm-white"
                  : "border-beige bg-pure-white text-charcoal hover:border-charcoal"
              )}
            >
              {category}
            </button>
          );
        })}
      </div>

      <div className="divide-y divide-beige rounded-card border border-beige bg-pure-white">
        {visible.map((item) => {
          const isOpen = openId === item.id;
          const panelId = `faq-panel-${item.id}`;
          const triggerId = `faq-trigger-${item.id}`;

          return (
            <div key={item.id} className="px-5 py-4 sm:px-6">
              <h2 className="text-base font-medium text-charcoal">
                <button
                  id={triggerId}
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={panelId}
                  onClick={() => setOpenId(isOpen ? null : item.id)}
                  className="flex w-full cursor-pointer items-center justify-between gap-4 py-1 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-charcoal"
                >
                  <div>
                    <span className="mb-1 block text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                      {item.category}
                    </span>
                    <span className="font-display text-xl font-medium text-charcoal sm:text-2xl">
                      {item.question}
                    </span>
                  </div>
                  <ChevronDown
                    className={cn(
                      "h-5 w-5 shrink-0 text-muted-brown transition-transform duration-200",
                      isOpen && "rotate-180 text-charcoal"
                    )}
                    aria-hidden="true"
                  />
                </button>
              </h2>
              <div
                id={panelId}
                role="region"
                aria-labelledby={triggerId}
                hidden={!isOpen}
                className="pt-3 text-sm leading-relaxed text-muted-brown"
              >
                {item.answer}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
