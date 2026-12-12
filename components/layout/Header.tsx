"use client";

import * as React from "react";
import Link from "next/link";
import Image from "next/image";
import {
  ArrowRight,
  ChevronDown,
  Heart,
  Menu,
  Search,
  ShoppingBag,
  User,
  X,
} from "lucide-react";
import { HEADER_NAV_CATEGORIES } from "@/data/navigation";
import { Badge, Drawer } from "@/components/ui";
import { cn } from "@/lib/utils";
import { HeaderAccountMenu } from "./HeaderAccountMenu";
import { HeaderSearch } from "./HeaderSearch";
import { useStorefront } from "./StorefrontProvider";
import { VelzoraLogo } from "./VelzoraLogo";

export function Header() {
  const { cartCount, wishlistCount, openBag } = useStorefront();

  const [isScrolled, setIsScrolled] = React.useState(false);
  const [activeMenuSlug, setActiveMenuSlug] = React.useState<string | null>(
    null
  );
  const [isMobileDrawerOpen, setIsMobileDrawerOpen] = React.useState(false);
  const [isMobileSearchOpen, setIsMobileSearchOpen] = React.useState(false);
  const [expandedMobileSlug, setExpandedMobileSlug] = React.useState<
    string | null
  >("shop-all");

  const closeMenuTimer = React.useRef<ReturnType<typeof setTimeout> | null>(
    null
  );

  React.useEffect(() => {
    const onScroll = () => setIsScrolled(window.scrollY > 10);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  React.useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setActiveMenuSlug(null);
        setIsMobileSearchOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const scheduleMenuClose = () => {
    if (closeMenuTimer.current) clearTimeout(closeMenuTimer.current);
    closeMenuTimer.current = setTimeout(() => setActiveMenuSlug(null), 130);
  };

  const openMenu = (slug: string) => {
    if (closeMenuTimer.current) clearTimeout(closeMenuTimer.current);
    setActiveMenuSlug(slug);
  };

  const activeCategory = HEADER_NAV_CATEGORIES.find(
    (cat) => cat.slug === activeMenuSlug
  );

  return (
    <header
      onMouseLeave={scheduleMenuClose}
      className={cn(
        "sticky top-0 z-40 w-full border-b transition-all duration-200",
        isScrolled
          ? "border-beige bg-warm-white/95 backdrop-blur-md shadow-soft"
          : "border-beige/80 bg-warm-white"
      )}
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:h-18 sm:px-6 lg:px-8">
        {/* Left: Mobile Drawer Trigger + Brand Logo */}
        <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
          <button
            type="button"
            onClick={() => setIsMobileDrawerOpen(true)}
            aria-label="Open navigation menu"
            className="inline-flex h-9 w-9 sm:h-10 sm:w-10 cursor-pointer items-center justify-center rounded-editorial text-charcoal transition-colors hover:bg-beige/40 lg:hidden"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>

          <Link
            href="/"
            aria-label="VELZORA home"
            className="inline-flex items-center rounded-subtle py-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-charcoal"
          >
            <VelzoraLogo size="sm" tone="dark" className="sm:hidden" />
            <VelzoraLogo
              withSymbol
              size="sm"
              tone="dark"
              className="hidden sm:inline-flex"
            />
          </Link>
        </div>

        {/* Center: Desktop Navigation with Mega-Menu */}
        <nav
          aria-label="Primary categories"
          className="hidden lg:flex lg:items-center lg:gap-0.5 xl:gap-1"
        >
          {HEADER_NAV_CATEGORIES.map((category) => {
            const isActive = activeMenuSlug === category.slug;
            return (
              <div
                key={category.slug}
                onMouseEnter={() => openMenu(category.slug)}
                onFocus={() => openMenu(category.slug)}
                className="relative"
              >
                <Link
                  href={category.href}
                  aria-expanded={isActive}
                  onClick={() => setActiveMenuSlug(null)}
                  className={cn(
                    "inline-flex items-center gap-1 rounded-editorial px-2 xl:px-3 py-2 text-xs font-medium uppercase tracking-[0.08em] xl:tracking-[0.1em] transition-colors whitespace-nowrap",
                    isActive
                      ? "bg-beige/45 text-charcoal"
                      : "text-charcoal/85 hover:bg-beige/30 hover:text-charcoal"
                  )}
                >
                  <span>{category.label}</span>
                  <ChevronDown
                    className={cn(
                      "h-3 w-3 text-muted-brown transition-transform duration-200",
                      isActive && "rotate-180"
                    )}
                    aria-hidden="true"
                  />
                </Link>
              </div>
            );
          })}
        </nav>

        {/* Right: Desktop Search + Utility Actions */}
        <div className="flex items-center gap-0.5 sm:gap-1.5 shrink-0">
          <HeaderSearch
            variant="desktop"
            onNavigate={() => setActiveMenuSlug(null)}
            className="hidden md:block"
          />

          <button
            type="button"
            onClick={() => setIsMobileSearchOpen((prev) => !prev)}
            aria-label={isMobileSearchOpen ? "Close search" : "Open search"}
            aria-expanded={isMobileSearchOpen}
            className="inline-flex h-9 w-9 sm:h-10 sm:w-10 cursor-pointer items-center justify-center rounded-editorial text-charcoal transition-colors hover:bg-beige/40 md:hidden"
          >
            {isMobileSearchOpen ? (
              <X className="h-4.5 w-4.5" aria-hidden="true" />
            ) : (
              <Search className="h-4.5 w-4.5" aria-hidden="true" />
            )}
          </button>

          <React.Suspense
            fallback={
              <span
                aria-hidden="true"
                className="inline-flex h-9 w-9 sm:h-10 sm:w-10 rounded-editorial bg-beige/30"
              />
            }
          >
            <HeaderAccountMenu />
          </React.Suspense>

          <Link
            href="/wishlist"
            aria-label={`Wishlist (${wishlistCount} saved)`}
            className="relative inline-flex h-9 w-9 sm:h-10 sm:w-10 items-center justify-center rounded-editorial text-charcoal transition-colors hover:bg-beige/40"
          >
            <Heart className="h-4.5 w-4.5" aria-hidden="true" />
            {wishlistCount > 0 && (
              <span className="absolute right-0.5 top-0.5 sm:right-1 sm:top-1 flex h-4 min-w-4 items-center justify-center rounded-pill bg-charcoal px-1 text-[10px] font-semibold leading-none text-warm-white tabular-nums">
                {wishlistCount}
              </span>
            )}
          </Link>

          <button
            type="button"
            onClick={openBag}
            aria-label={`Shopping bag (${cartCount} items)`}
            className="relative inline-flex h-9 w-9 sm:h-10 sm:w-10 cursor-pointer items-center justify-center rounded-editorial text-charcoal transition-colors hover:bg-beige/40"
          >
            <ShoppingBag className="h-4.5 w-4.5" aria-hidden="true" />
            {cartCount > 0 && (
              <span className="absolute right-0.5 top-0.5 sm:right-1 sm:top-1 flex h-4 min-w-4 items-center justify-center rounded-pill bg-charcoal px-1 text-[10px] font-semibold leading-none text-warm-white tabular-nums">
                {cartCount}
              </span>
            )}
          </button>
        </div>
      </div>

      {/* Mobile Expandable Search Bar */}
      {isMobileSearchOpen && (
        <div className="border-t border-beige bg-pure-white px-4 py-3 md:hidden">
          <HeaderSearch
            variant="mobile"
            autoFocus
            onNavigate={() => setIsMobileSearchOpen(false)}
          />
        </div>
      )}

      {/* Desktop Full-Width Mega Menu */}
      {activeCategory && (
        <div
          onMouseEnter={() => openMenu(activeCategory.slug)}
          onMouseLeave={scheduleMenuClose}
          className="hidden lg:block absolute left-0 right-0 top-full border-b border-beige bg-pure-white shadow-elevated"
        >
          <div className="mx-auto grid max-w-7xl grid-cols-12 gap-8 px-8 py-8">
            <div className="col-span-3 flex flex-col justify-between border-r border-beige/70 pr-6">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
                  Department
                </p>
                <h3 className="mt-1 font-display text-3xl font-medium text-charcoal">
                  {activeCategory.label}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-brown">
                  {activeCategory.description}
                </p>
              </div>
              <Link
                href={activeCategory.href}
                onClick={() => setActiveMenuSlug(null)}
                className="mt-6 inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.12em] text-charcoal hover:underline underline-offset-4"
              >
                Explore {activeCategory.label}
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>

            <div className="col-span-5 grid grid-cols-2 gap-6">
              {activeCategory.columns.map((col) => (
                <div key={col.heading} className="flex flex-col gap-3">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                    {col.heading}
                  </p>
                  <ul className="flex flex-col gap-2">
                    {col.links.map((link) => (
                      <li key={`${col.heading}-${link.label}`}>
                        <Link
                          href={link.href}
                          onClick={() => setActiveMenuSlug(null)}
                          className="text-sm text-charcoal/85 transition-colors hover:text-charcoal hover:underline underline-offset-4"
                        >
                          {link.label}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>

            <div className="col-span-4">
              <Link
                href={activeCategory.featured.href}
                onClick={() => setActiveMenuSlug(null)}
                className="group flex items-center gap-4 rounded-card border border-beige bg-warm-white p-3 transition-colors hover:border-muted-brown"
              >
                <div className="relative h-28 w-24 shrink-0 overflow-hidden rounded-editorial bg-beige-soft">
                  <Image
                    src={activeCategory.featured.image}
                    alt={activeCategory.featured.imageAlt}
                    fill
                    sizes="96px"
                    className="object-cover transition-transform duration-500 group-hover:scale-105"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <Badge variant="demo" size="sm" className="w-fit">
                    Featured Edit
                  </Badge>
                  <p className="font-display text-lg font-medium text-charcoal">
                    {activeCategory.featured.title}
                  </p>
                  <span className="inline-flex items-center gap-1 text-xs text-muted-brown group-hover:text-charcoal">
                    {activeCategory.featured.subtitle}
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </span>
                </div>
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* Mobile Slide-In Navigation Drawer */}
      <Drawer
        open={isMobileDrawerOpen}
        onClose={() => setIsMobileDrawerOpen(false)}
        side="left"
        size="md"
        title="VELZORA"
        subtitle="Everything You Love. All in One Place."
        footer={
          <div className="grid grid-cols-2 gap-2.5">
            <Link
              href="/account"
              onClick={() => setIsMobileDrawerOpen(false)}
              className="inline-flex h-10 items-center justify-center gap-1.5 rounded-editorial border border-beige bg-transparent px-3 text-xs font-medium uppercase tracking-[0.08em] text-charcoal hover:bg-beige/40"
            >
              <User className="h-3.5 w-3.5" aria-hidden="true" />
              Account
            </Link>
            <Link
              href="/wishlist"
              onClick={() => setIsMobileDrawerOpen(false)}
              className="inline-flex h-10 items-center justify-center gap-1.5 rounded-editorial bg-charcoal px-3 text-xs font-medium uppercase tracking-[0.08em] text-warm-white hover:bg-charcoal/90"
            >
              <Heart className="h-3.5 w-3.5" aria-hidden="true" />
              Wishlist ({wishlistCount})
            </Link>
          </div>
        }
      >
        <div className="flex flex-col gap-5">
          <HeaderSearch
            variant="mobile"
            onNavigate={() => setIsMobileDrawerOpen(false)}
          />

          <nav aria-label="Mobile navigation" className="flex flex-col divide-y divide-beige/70">
            {HEADER_NAV_CATEGORIES.map((category) => {
              const isExpanded = expandedMobileSlug === category.slug;
              return (
                <div key={category.slug} className="py-2.5">
                  <div className="flex items-center justify-between">
                    <Link
                      href={category.href}
                      onClick={() => setIsMobileDrawerOpen(false)}
                      className="text-sm font-medium uppercase tracking-[0.08em] text-charcoal"
                    >
                      {category.label}
                    </Link>
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedMobileSlug(isExpanded ? null : category.slug)
                      }
                      aria-expanded={isExpanded}
                      aria-label={`Toggle ${category.label} links`}
                      className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-subtle text-muted-brown hover:bg-beige/40"
                    >
                      <ChevronDown
                        className={cn(
                          "h-4 w-4 transition-transform",
                          isExpanded && "rotate-180"
                        )}
                        aria-hidden="true"
                      />
                    </button>
                  </div>

                  {isExpanded && (
                    <div className="mt-2 flex flex-col gap-2 pl-2">
                      {category.columns.flatMap((col) => col.links).map((link) => (
                        <Link
                          key={`${category.slug}-${link.label}`}
                          href={link.href}
                          onClick={() => setIsMobileDrawerOpen(false)}
                          className="py-1 text-sm text-muted-brown hover:text-charcoal"
                        >
                          {link.label}
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </nav>
        </div>
      </Drawer>
    </header>
  );
}
