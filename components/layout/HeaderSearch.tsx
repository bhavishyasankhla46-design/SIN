"use client";

import * as React from "react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { ArrowRight, Clock, Search, Tag, Trash2, X } from "lucide-react";
import { formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

const RECENT_SEARCHES_KEY = "velzora_recent_searches_v1";
const EMPTY_RECENT: string[] = [];
const recentListeners = new Set<() => void>();
let cachedRecentRaw: string | null = null;
let cachedRecentValue: string[] = EMPTY_RECENT;

function readRecentSearches(): string[] {
  if (typeof window === "undefined") return EMPTY_RECENT;
  try {
    const raw = window.localStorage.getItem(RECENT_SEARCHES_KEY);
    if (raw === cachedRecentRaw) return cachedRecentValue;
    cachedRecentRaw = raw;
    if (!raw) {
      cachedRecentValue = EMPTY_RECENT;
      return EMPTY_RECENT;
    }
    const parsed = JSON.parse(raw) as unknown;
    cachedRecentValue = Array.isArray(parsed)
      ? parsed.filter((item): item is string => typeof item === "string")
      : EMPTY_RECENT;
    return cachedRecentValue;
  } catch {
    return EMPTY_RECENT;
  }
}

function writeRecentSearches(next: string[]) {
  if (typeof window === "undefined") return;
  try {
    const serialized = JSON.stringify(next.slice(0, 6));
    cachedRecentRaw = serialized;
    cachedRecentValue = next.slice(0, 6);
    window.localStorage.setItem(RECENT_SEARCHES_KEY, serialized);
  } catch {
    // Ignore storage errors
  }
  recentListeners.forEach((listener) => listener());
}

function subscribeRecentSearches(listener: () => void): () => void {
  recentListeners.add(listener);
  return () => {
    recentListeners.delete(listener);
  };
}

export function saveRecentSearch(term: string) {
  const cleaned = term.trim();
  if (!cleaned) return;
  const current = readRecentSearches();
  const next = [
    cleaned,
    ...current.filter((item) => item.toLowerCase() !== cleaned.toLowerCase()),
  ].slice(0, 6);
  writeRecentSearches(next);
}

interface SuggestApiResponse {
  configured: boolean;
  error?: string;
  categories: { label: string; subtitle: string; href: string }[];
  brands: string[];
  products: {
    id: string;
    slug: string;
    name: string;
    brand: string;
    categoryName: string;
    price: number;
    image: string;
  }[];
}

interface AutocompleteSuggestion {
  id: string;
  kind: "recent" | "category" | "brand" | "product" | "query";
  label: string;
  subtitle?: string;
  href: string;
  image?: string;
  price?: number;
  searchTermToSave?: string;
}

export interface HeaderSearchProps {
  variant?: "desktop" | "mobile";
  autoFocus?: boolean;
  onNavigate?: () => void;
  className?: string;
}

export function HeaderSearch({
  variant = "desktop",
  autoFocus = false,
  onNavigate,
  className,
}: HeaderSearchProps) {
  const router = useRouter();
  const containerRef = React.useRef<HTMLDivElement>(null);
  const inputRef = React.useRef<HTMLInputElement>(null);
  const listboxId = React.useId();

  const [query, setQuery] = React.useState("");
  const [isOpen, setIsOpen] = React.useState(false);
  const [highlightedIndex, setHighlightedIndex] = React.useState(-1);
  const [apiResult, setApiResult] = React.useState<SuggestApiResponse | null>(
    null
  );

  const recentSearches = React.useSyncExternalStore(
    subscribeRecentSearches,
    readRecentSearches,
    () => EMPTY_RECENT
  );

  React.useEffect(() => {
    const handleMouseDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
        setHighlightedIndex(-1);
      }
    };
    document.addEventListener("mousedown", handleMouseDown);
    return () => document.removeEventListener("mousedown", handleMouseDown);
  }, []);

  React.useEffect(() => {
    if (!isOpen) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(
          `/api/catalog/suggest?q=${encodeURIComponent(query.trim())}`,
          { signal: controller.signal }
        );
        const data = (await res.json()) as SuggestApiResponse;
        setApiResult(data);
      } catch (err) {
        if ((err as { name?: string })?.name !== "AbortError") {
          setApiResult({
            configured: false,
            error: "Unable to load live suggestions.",
            categories: [],
            brands: [],
            products: [],
          });
        }
      }
    }, 150);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, isOpen]);

  const suggestions = React.useMemo<AutocompleteSuggestion[]>(() => {
    const q = query.trim();

    if (!q) {
      const recentItems: AutocompleteSuggestion[] = recentSearches.map(
        (term) => ({
          id: `recent-${term}`,
          kind: "recent",
          label: term,
          subtitle: "Recent search",
          href: `/search?q=${encodeURIComponent(term)}`,
          searchTermToSave: term,
        })
      );

      const catItems: AutocompleteSuggestion[] = (
        apiResult?.categories ?? []
      ).map((cat) => ({
        id: `pop-${cat.href}`,
        kind: "category",
        label: cat.label,
        subtitle: cat.subtitle,
        href: cat.href,
      }));

      return [...recentItems, ...catItems];
    }

    const catMatches: AutocompleteSuggestion[] = (
      apiResult?.categories ?? []
    ).map((cat) => ({
      id: `cat-${cat.href}-${cat.label}`,
      kind: "category",
      label: cat.label,
      subtitle: cat.subtitle,
      href: cat.href,
    }));

    const brandMatches: AutocompleteSuggestion[] = (apiResult?.brands ?? []).map(
      (brand) => ({
        id: `brand-${brand}`,
        kind: "brand",
        label: brand,
        subtitle: "Brand",
        href: `/search?q=${encodeURIComponent(brand)}`,
        searchTermToSave: brand,
      })
    );

    const prodMatches: AutocompleteSuggestion[] = (
      apiResult?.products ?? []
    ).map((product) => ({
      id: `prod-${product.id}`,
      kind: "product",
      label: product.name,
      subtitle: `${product.brand} · ${product.categoryName}`,
      href: `/product/${product.slug}`,
      image: product.image,
      price: product.price,
      searchTermToSave: q,
    }));

    return [
      ...catMatches,
      ...brandMatches,
      ...prodMatches,
      {
        id: "search-all-query",
        kind: "query",
        label: `View all results for “${q}”`,
        href: `/search?q=${encodeURIComponent(q)}`,
        searchTermToSave: q,
      },
    ];
  }, [query, recentSearches, apiResult]);

  const navigateToSuggestion = (item: AutocompleteSuggestion) => {
    if (item.searchTermToSave) {
      saveRecentSearch(item.searchTermToSave);
    }
    setIsOpen(false);
    setHighlightedIndex(-1);
    onNavigate?.();
    router.push(item.href);
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    if (highlightedIndex >= 0 && suggestions[highlightedIndex]) {
      navigateToSuggestion(suggestions[highlightedIndex]);
      return;
    }
    const trimmed = query.trim();
    if (trimmed) {
      saveRecentSearch(trimmed);
    }
    setIsOpen(false);
    setHighlightedIndex(-1);
    onNavigate?.();
    router.push(
      trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : "/search"
    );
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (!isOpen && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      setIsOpen(true);
      return;
    }

    if (event.key === "ArrowDown") {
      event.preventDefault();
      setHighlightedIndex((prev) =>
        suggestions.length === 0 ? -1 : (prev + 1) % suggestions.length
      );
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setHighlightedIndex((prev) =>
        suggestions.length === 0
          ? -1
          : (prev - 1 + suggestions.length) % suggestions.length
      );
    } else if (event.key === "Escape") {
      setIsOpen(false);
      setHighlightedIndex(-1);
    }
  };

  const showDropdown =
    isOpen && (suggestions.length > 0 || apiResult?.configured === false);
  const activeOptionId =
    highlightedIndex >= 0 && suggestions[highlightedIndex]
      ? `${listboxId}-opt-${highlightedIndex}`
      : undefined;

  return (
    <div ref={containerRef} className={cn("relative", className)}>
      <form
        onSubmit={handleSubmit}
        role="search"
        className="relative flex items-center"
      >
        <Search
          className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-muted-brown"
          aria-hidden="true"
        />
        <input
          ref={inputRef}
          type="text"
          role="combobox"
          autoFocus={autoFocus}
          value={query}
          onFocus={() => setIsOpen(true)}
          onChange={(event) => {
            setQuery(event.target.value);
            setIsOpen(true);
            setHighlightedIndex(-1);
          }}
          onKeyDown={handleKeyDown}
          placeholder={
            variant === "mobile"
              ? "Search products, brands, categories..."
              : "Search VELZORA..."
          }
          aria-label="Search VELZORA catalog"
          aria-expanded={showDropdown}
          aria-controls={listboxId}
          aria-autocomplete="list"
          aria-activedescendant={activeOptionId}
          className={cn(
            "rounded-editorial border border-beige bg-pure-white text-charcoal placeholder:text-muted-brown transition-all focus:border-charcoal focus:outline-none",
            variant === "desktop"
              ? "h-9 w-40 pl-8 pr-7 text-xs focus:w-56 lg:w-36 lg:focus:w-60 xl:w-52 xl:focus:w-64"
              : "h-10 w-full pl-9 pr-8 text-sm"
          )}
        />
        {query && (
          <button
            type="button"
            onClick={() => {
              setQuery("");
              setHighlightedIndex(-1);
              inputRef.current?.focus();
            }}
            aria-label="Clear search query"
            className="absolute right-2 inline-flex h-5 w-5 cursor-pointer items-center justify-center rounded-subtle text-muted-brown hover:text-charcoal"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        )}
      </form>

      {showDropdown && (
        <div
          id={listboxId}
          role="listbox"
          aria-label="Search suggestions"
          className={cn(
            "absolute top-full z-50 mt-2 max-h-[70vh] overflow-y-auto rounded-card border border-beige bg-pure-white p-2 shadow-elevated",
            variant === "desktop" ? "right-0 w-80 sm:w-96" : "left-0 right-0"
          )}
        >
          {apiResult?.configured === false && (
            <p className="mb-1 rounded-editorial bg-warning-bg px-2.5 py-2 text-[11px] text-warning">
              Database not connected: configure Supabase env vars for live
              autocomplete.
            </p>
          )}

          {!query.trim() && recentSearches.length > 0 && (
            <div className="flex items-center justify-between px-2.5 py-1.5">
              <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                Recent Searches
              </span>
              <button
                type="button"
                onClick={() => writeRecentSearches(EMPTY_RECENT)}
                className="inline-flex cursor-pointer items-center gap-1 text-[10px] uppercase tracking-[0.1em] text-muted-brown hover:text-charcoal"
              >
                <Trash2 className="h-3 w-3" aria-hidden="true" />
                Clear
              </button>
            </div>
          )}

          {suggestions.map((item, index) => {
            const isHighlighted = index === highlightedIndex;
            const prevKind = index > 0 ? suggestions[index - 1].kind : null;
            const showCategoryHeader =
              !query.trim() && item.kind === "category" && prevKind !== "category";

            return (
              <React.Fragment key={item.id}>
                {showCategoryHeader && (
                  <p className="mt-1 border-t border-beige/60 px-2.5 py-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                    Popular Departments
                  </p>
                )}

                <button
                  id={`${listboxId}-opt-${index}`}
                  type="button"
                  role="option"
                  aria-selected={isHighlighted}
                  onMouseEnter={() => setHighlightedIndex(index)}
                  onClick={() => navigateToSuggestion(item)}
                  className={cn(
                    "flex w-full cursor-pointer items-center gap-3 rounded-editorial px-2.5 py-2 text-left transition-colors",
                    isHighlighted
                      ? "bg-beige/45 text-charcoal"
                      : "hover:bg-beige/25"
                  )}
                >
                  {item.image ? (
                    <div className="relative h-10 w-8 shrink-0 overflow-hidden rounded-subtle bg-beige-soft">
                      <Image
                        src={item.image}
                        alt={item.label}
                        fill
                        sizes="32px"
                        className="object-cover"
                      />
                    </div>
                  ) : item.kind === "recent" ? (
                    <Clock
                      className="h-4 w-4 shrink-0 text-muted-brown"
                      aria-hidden="true"
                    />
                  ) : item.kind === "query" ? (
                    <ArrowRight
                      className="h-4 w-4 shrink-0 text-charcoal"
                      aria-hidden="true"
                    />
                  ) : (
                    <Tag
                      className="h-4 w-4 shrink-0 text-muted-brown"
                      aria-hidden="true"
                    />
                  )}

                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-charcoal">
                      {item.label}
                    </p>
                    {item.subtitle && (
                      <p className="truncate text-[11px] text-muted-brown">
                        {item.subtitle}
                      </p>
                    )}
                  </div>

                  {typeof item.price === "number" && (
                    <span className="shrink-0 text-xs font-semibold text-charcoal tabular-nums">
                      {formatINR(item.price)}
                    </span>
                  )}
                </button>
              </React.Fragment>
            );
          })}
        </div>
      )}
    </div>
  );
}
