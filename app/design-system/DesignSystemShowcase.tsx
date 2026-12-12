"use client";

import * as React from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  Copy,
  Mail,
  Menu,
  Search,
  ShoppingBag,
  Sparkles,
} from "lucide-react";
import { VelzoraLogo, VelzoraSymbol } from "@/components/layout";
import {
  Badge,
  Breadcrumbs,
  Button,
  Drawer,
  Input,
  Modal,
  Price,
  Rating,
  Select,
  Skeleton,
  SkeletonProductCard,
  SkeletonText,
  useToast,
} from "@/components/ui";
import { PALETTE_TOKENS, SITE_CONFIG } from "@/data/site";

const SECTION_LINKS = [
  { id: "brand", label: "Brand & Logo" },
  { id: "palette", label: "Palette" },
  { id: "typography", label: "Typography" },
  { id: "spacing", label: "Spacing & Radius" },
  { id: "buttons", label: "Buttons" },
  { id: "inputs", label: "Inputs & Validation" },
  { id: "badges", label: "Badges & Rating" },
  { id: "price", label: "Price (INR)" },
  { id: "navigation", label: "Breadcrumbs & Skeleton" },
  { id: "overlays", label: "Modal, Drawer & Toast" },
] as const;

export function DesignSystemShowcase() {
  const { toast } = useToast();

  // Interactive component states
  const [loadingButton, setLoadingButton] = React.useState(false);
  const [userRating, setUserRating] = React.useState(4);
  const [selectedCategory, setSelectedCategory] = React.useState("fashion");
  const [email, setEmail] = React.useState("");
  const [emailError, setEmailError] = React.useState("");
  const [isModalOpen, setIsModalOpen] = React.useState(false);
  const [isRightDrawerOpen, setIsRightDrawerOpen] = React.useState(false);
  const [isLeftDrawerOpen, setIsLeftDrawerOpen] = React.useState(false);

  const handleCopyHex = async (name: string, hex: string) => {
    try {
      await navigator.clipboard.writeText(hex);
      toast({
        variant: "success",
        title: `Copied ${name} (${hex})`,
        description: "Hex value copied to clipboard.",
      });
    } catch {
      toast({
        variant: "info",
        title: `${name}: ${hex}`,
        description: "Clipboard permission unavailable in this browser context.",
      });
    }
  };

  const handleLoadingDemo = () => {
    setLoadingButton(true);
    setTimeout(() => {
      setLoadingButton(false);
      toast({
        variant: "success",
        title: "Action completed",
        description: "Button loading state resolved cleanly.",
      });
    }, 1200);
  };

  const handleNewsletterValidation = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = email.trim();
    if (!trimmed) {
      setEmailError("Please enter your email address.");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setEmailError("Enter a valid email address (e.g. name@domain.com).");
      return;
    }
    setEmailError("");
    toast({
      variant: "success",
      title: "Validation passed",
      description: `Verified input formatting for ${trimmed}.`,
    });
  };

  return (
    <div className="min-h-screen bg-warm-white text-charcoal">
      {/* Top Dev Header */}
      <header className="sticky top-0 z-30 border-b border-beige bg-warm-white/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.1em] text-muted-brown transition-colors hover:text-charcoal shrink-0"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Home</span>
            </Link>
            <span className="h-4 w-px bg-beige shrink-0" aria-hidden="true" />
            <VelzoraLogo size="sm" tone="dark" />
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <Badge variant="demo" size="sm" className="sm:px-2.5 sm:py-1 sm:text-[11px]">
              Dev Only<span className="hidden sm:inline"> · Design System</span>
            </Badge>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setIsLeftDrawerOpen(true)}
              leftIcon={<Menu className="h-3.5 w-3.5" />}
              aria-label="Open design system sections"
              className="px-2.5 lg:hidden"
            >
              <span className="hidden sm:inline">Sections</span>
            </Button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-10 px-4 py-10 sm:px-6 lg:grid-cols-12 lg:px-8">
        {/* Desktop Sidebar TOC */}
        <aside className="hidden lg:col-span-3 lg:block">
          <nav
            aria-label="Design system sections"
            className="sticky top-24 rounded-card border border-beige bg-pure-white p-5"
          >
            <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              Foundations & Primitives
            </p>
            <ul className="flex flex-col gap-1">
              {SECTION_LINKS.map((item) => (
                <li key={item.id}>
                  <a
                    href={`#${item.id}`}
                    className="block rounded-editorial px-3 py-2 text-sm text-charcoal/85 transition-colors hover:bg-beige/35 hover:text-charcoal"
                  >
                    {item.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </aside>

        {/* Main Content */}
        <main className="flex flex-col gap-14 lg:col-span-9">
          {/* Intro */}
          <section className="border-b border-beige pb-8">
            <p className="text-xs uppercase tracking-[0.16em] text-muted-brown">
              VELZORA UI Architecture
            </p>
            <h1 className="mt-2 font-display text-4xl font-normal tracking-tight text-charcoal sm:text-5xl">
              Editorial Design System
            </h1>
            <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted-brown sm:text-base">
              Warm editorial minimalism built for VELZORA India. Every token,
              typography style, and interactive primitive below is live and
              verified across mobile, tablet, and desktop viewports.
            </p>
          </section>

          {/* 1. Brand & Logo */}
          <section id="brand" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="01 · Identity"
              title="Logo, Brand Symbol & Tagline"
              description="Custom SVG wordmark paired with our faceted diamond V monogram."
            />

            <div className="grid gap-4 md:grid-cols-2">
              <div className="flex flex-col justify-between gap-6 rounded-card border border-beige bg-pure-white p-6 sm:p-8">
                <span className="text-[11px] uppercase tracking-[0.14em] text-muted-brown">
                  Light Surface (#FFFFFF / #F7F5F1)
                </span>
                <VelzoraLogo withSymbol withTagline size="lg" tone="dark" />
                <div className="flex items-center gap-4 border-t border-beige/70 pt-4">
                  <VelzoraSymbol size={24} />
                  <VelzoraSymbol size={32} />
                  <VelzoraSymbol variant="badge" size={36} />
                  <span className="text-xs text-muted-brown">
                    Symbol presets (24px / 32px / 36px badge)
                  </span>
                </div>
              </div>

              <div className="flex flex-col justify-between gap-6 rounded-card border border-charcoal bg-charcoal p-6 text-warm-white sm:p-8">
                <span className="text-[11px] uppercase tracking-[0.14em] text-beige">
                  Charcoal Surface (#0B0908)
                </span>
                <VelzoraLogo withSymbol withTagline size="lg" tone="light" />
                <div className="flex items-center gap-4 border-t border-warm-white/15 pt-4">
                  <VelzoraSymbol size={24} className="text-warm-white" />
                  <VelzoraSymbol size={32} className="text-beige" />
                  <span className="text-xs text-beige/80">
                    Inherits `currentColor` cleanly
                  </span>
                </div>
              </div>
            </div>
          </section>

          {/* 2. Palette */}
          <section id="palette" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="02 · Color Tokens"
              title="VELZORA Editorial Palette"
              description="Click any swatch to copy its hex code."
            />

            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {PALETTE_TOKENS.map((swatch) => (
                <button
                  key={swatch.hex}
                  type="button"
                  onClick={() => handleCopyHex(swatch.name, swatch.hex)}
                  className="group flex flex-col overflow-hidden rounded-card border border-beige bg-pure-white text-left transition-shadow hover:shadow-soft cursor-pointer"
                >
                  <div
                    className="flex h-24 w-full items-end justify-end p-3 border-b border-beige/60"
                    style={{ backgroundColor: swatch.hex }}
                  >
                    <span className="inline-flex items-center gap-1 rounded-subtle bg-pure-white/90 px-2 py-0.5 font-mono text-[11px] text-charcoal shadow-xs">
                      <Copy className="h-3 w-3" aria-hidden="true" />
                      {swatch.hex}
                    </span>
                  </div>
                  <div className="flex flex-col gap-1 p-4">
                    <span className="text-sm font-semibold text-charcoal">
                      {swatch.name}
                    </span>
                    <code className="font-mono text-[11px] text-muted-brown">
                      {swatch.tailwind}
                    </code>
                    <p className="mt-1 text-xs text-muted-brown">
                      {swatch.usage}
                    </p>
                  </div>
                </button>
              ))}
            </div>
          </section>

          {/* 3. Typography */}
          <section id="typography" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="03 · Typography"
              title="Cormorant Garamond + Plus Jakarta Sans"
              description="Loaded locally via next/font/google with optical display hierarchy."
            />

            <div className="flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-6 sm:p-8">
              <div className="border-b border-beige/70 pb-5">
                <span className="font-mono text-[11px] text-muted-brown">
                  Display H1 · font-display · 48px–60px
                </span>
                <p className="mt-2 font-display text-4xl font-normal leading-tight text-charcoal sm:text-5xl">
                  Quiet Luxury for Everyday Rituals
                </p>
              </div>

              <div className="border-b border-beige/70 pb-5">
                <span className="font-mono text-[11px] text-muted-brown">
                  Editorial Italic · font-display italic
                </span>
                <p className="mt-2 font-display text-2xl italic text-charcoal sm:text-3xl">
                  “{SITE_CONFIG.tagline}”
                </p>
              </div>

              <div className="grid gap-6 sm:grid-cols-2">
                <div>
                  <span className="font-mono text-[11px] text-muted-brown">
                    Body Copy · font-sans · 15px
                  </span>
                  <p className="mt-2 text-sm leading-relaxed text-charcoal/90">
                    Clean geometric legibility for product specifications, Indian
                    shipping estimates, and seamless checkout forms.
                  </p>
                </div>
                <div>
                  <span className="font-mono text-[11px] text-muted-brown">
                    Monospace Metadata · font-mono · 12px
                  </span>
                  <p className="mt-2 font-mono text-xs text-muted-brown">
                    SKU: VLZ-LIN-2026-004 · HSN: 6204 · GST: 12%
                  </p>
                </div>
              </div>
            </div>
          </section>

          {/* 4. Spacing & Radius */}
          <section id="spacing" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="04 · Geometry"
              title="Spacing & Radius Scale"
              description="Restrained architectural corners (2px–8px) and 4px baseline spacing."
            />

            <div className="grid gap-4 rounded-card border border-beige bg-pure-white p-6 sm:grid-cols-2">
              <div className="flex flex-col gap-3">
                <p className="text-xs font-medium uppercase tracking-[0.1em] text-muted-brown">
                  Border Radii
                </p>
                <div className="flex flex-wrap gap-3">
                  {[
                    { label: "Subtle (2px)", cls: "rounded-subtle" },
                    { label: "Editorial (4px)", cls: "rounded-editorial" },
                    { label: "Card (6px)", cls: "rounded-card" },
                    { label: "Modal (8px)", cls: "rounded-modal" },
                    { label: "Pill", cls: "rounded-pill" },
                  ].map((r) => (
                    <div
                      key={r.label}
                      className={`flex h-14 w-28 items-center justify-center border border-charcoal/30 bg-warm-white px-2 text-center text-[11px] font-medium ${r.cls}`}
                    >
                      {r.label}
                    </div>
                  ))}
                </div>
              </div>

              <div className="flex flex-col gap-3">
                <p className="text-xs font-medium uppercase tracking-[0.1em] text-muted-brown">
                  Spacing Rhythm
                </p>
                <div className="flex flex-col gap-2">
                  {[
                    { name: "4px (space-1)", width: "w-4" },
                    { name: "8px (space-2)", width: "w-8" },
                    { name: "16px (space-4)", width: "w-16" },
                    { name: "24px (space-6)", width: "w-24" },
                    { name: "48px (space-12)", width: "w-32 sm:w-48" },
                  ].map((s) => (
                    <div key={s.name} className="flex items-center gap-3">
                      <div className={`h-3 shrink-0 bg-charcoal ${s.width}`} />
                      <span className="font-mono text-xs text-muted-brown">
                        {s.name}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>

          {/* 5. Buttons */}
          <section id="buttons" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="05 · Actions"
              title="Buttons"
              description="Primary, secondary, and ghost variants across sizes, icons, loading, and disabled states."
            />

            <div className="flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-6">
              <div className="flex flex-wrap items-center gap-3">
                <Button variant="primary">Primary CTA</Button>
                <Button variant="secondary">Secondary Outline</Button>
                <Button variant="ghost">Ghost Action</Button>
                <Button
                  variant="primary"
                  isLoading={loadingButton}
                  onClick={handleLoadingDemo}
                >
                  {loadingButton ? "Saving..." : "Test Loading"}
                </Button>
                <Button variant="secondary" disabled>
                  Disabled
                </Button>
              </div>

              <div className="flex flex-wrap items-center gap-3 border-t border-beige/70 pt-5">
                <Button size="sm" variant="primary">
                  Small
                </Button>
                <Button size="md" variant="primary">
                  Medium
                </Button>
                <Button
                  size="lg"
                  variant="primary"
                  rightIcon={<ArrowRight className="h-4 w-4" />}
                >
                  Large With Icon
                </Button>
                <Button
                  size="icon"
                  variant="secondary"
                  aria-label="Open bag preview"
                  onClick={() => setIsRightDrawerOpen(true)}
                >
                  <ShoppingBag className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </section>

          {/* 6. Inputs & Select */}
          <section id="inputs" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="06 · Forms"
              title="Input, Select & Validation"
              description="Accessible labels, helper text, adornments, and client validation states."
            />

            <form
              onSubmit={handleNewsletterValidation}
              noValidate
              className="grid gap-5 rounded-card border border-beige bg-pure-white p-6 sm:grid-cols-2"
            >
              <Input
                label="Search Catalog"
                placeholder="Search linen shirts, ceramic vases..."
                leftAdornment={<Search className="h-4 w-4" />}
              />

              <Select
                label="Category Department"
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value)}
                options={[
                  { label: "Fashion & Apparel", value: "fashion" },
                  { label: "Home & Living Objects", value: "home" },
                  { label: "Beauty & Skincare", value: "beauty" },
                  { label: "Lifestyle Tech (Coming Soon)", value: "tech", disabled: true },
                ]}
                helperText="Select a department to filter catalog attributes."
              />

              <Input
                label="Email Address (Interactive Validation)"
                type="email"
                required
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (emailError) setEmailError("");
                }}
                error={emailError}
                placeholder="aarav@example.in"
                leftAdornment={<Mail className="h-4 w-4" />}
                helperText={
                  !emailError
                    ? "Submit an empty or invalid email to test error state."
                    : undefined
                }
              />

              <Input
                label="PIN Code (Disabled Sample)"
                defaultValue="400001"
                disabled
                helperText="Standard Mumbai Fort delivery zone."
              />

              <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
                <Button type="submit" variant="primary">
                  Validate Input
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => {
                    setEmail("");
                    setEmailError("");
                  }}
                >
                  Reset Form
                </Button>
              </div>
            </form>
          </section>

          {/* 7. Badges & Ratings */}
          <section id="badges" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="07 · Metadata"
              title="Badges & Rating"
              description="Editorial tags including explicit Demo labels and interactive star ratings."
            />

            <div className="grid gap-5 rounded-card border border-beige bg-pure-white p-6 md:grid-cols-2">
              <div className="flex flex-col gap-3">
                <p className="text-xs font-medium uppercase tracking-[0.1em] text-muted-brown">
                  Badge Variants
                </p>
                <div className="flex flex-wrap gap-2">
                  <Badge variant="default">Default</Badge>
                  <Badge variant="charcoal">New Arrival</Badge>
                  <Badge variant="beige">Limited Edition</Badge>
                  <Badge variant="outline">100% Linen</Badge>
                  <Badge variant="success">In Stock</Badge>
                  <Badge variant="warning">Low Stock</Badge>
                  <Badge variant="error">Sold Out</Badge>
                  <Badge variant="demo">Demo Content</Badge>
                </div>
              </div>

              <div className="flex flex-col gap-3">
                <p className="text-xs font-medium uppercase tracking-[0.1em] text-muted-brown">
                  Ratings (Static & Interactive)
                </p>
                <div className="flex flex-col gap-2.5">
                  <Rating value={4.8} reviewCount={142} size="sm" />
                  <Rating value={3.5} reviewCount={28} size="md" />
                  <div className="flex flex-wrap items-center gap-3 pt-1">
                    <Rating
                      value={userRating}
                      onChange={setUserRating}
                      size="lg"
                      showValue
                    />
                    <span className="text-xs text-muted-brown">
                      Click stars to test ({userRating}/5)
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* 8. Price Display */}
          <section id="price" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="08 · Commerce (INR)"
              title="Price Display"
              description="Indian numbering system (en-IN) with automatic MRP strikethrough and discount %."
            />

            <div className="grid gap-4 rounded-card border border-beige bg-pure-white p-6 sm:grid-cols-3">
              <div className="flex flex-col gap-1.5">
                <span className="text-xs text-muted-brown">Standard INR</span>
                <Price amount={4999} size="md" />
              </div>

              <div className="flex flex-col gap-1.5">
                <span className="text-xs text-muted-brown">
                  Discounted + Auto %
                </span>
                <Price amount={6499} compareAtAmount={8999} size="md" />
              </div>

              <div className="flex flex-col gap-1.5">
                <span className="text-xs text-muted-brown">
                  Lakh Grouping (Large)
                </span>
                <Price amount={124999} compareAtAmount={149999} size="lg" />
              </div>
            </div>
          </section>

          {/* 9. Breadcrumbs & Skeletons */}
          <section id="navigation" className="scroll-mt-24 flex flex-col gap-5">
            <SectionHeading
              eyebrow="09 · Structure & Loading"
              title="Breadcrumbs & Skeletons"
              description="Semantic hierarchy links and shimmer placeholders for async loading states."
            />

            <div className="flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-6">
              <div>
                <p className="mb-2 text-xs font-medium uppercase tracking-[0.1em] text-muted-brown">
                  Breadcrumbs
                </p>
                <Breadcrumbs
                  items={[
                    { label: "Home", href: "/" },
                    { label: "Design System", href: "/design-system" },
                    { label: "Handloom Linen Overshirt" },
                  ]}
                />
              </div>

              <div className="grid gap-6 border-t border-beige/70 pt-5 md:grid-cols-2">
                <div className="flex flex-col gap-3">
                  <p className="text-xs font-medium uppercase tracking-[0.1em] text-muted-brown">
                    Text & Inline Skeletons
                  </p>
                  <Skeleton className="h-7 w-1/2" />
                  <SkeletonText lines={3} />
                </div>

                <div>
                  <p className="mb-3 text-xs font-medium uppercase tracking-[0.1em] text-muted-brown">
                    Product Card Skeleton
                  </p>
                  <div className="max-w-xs">
                    <SkeletonProductCard />
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* 10. Modal, Drawer & Toast */}
          <section id="overlays" className="scroll-mt-24 flex flex-col gap-5 pb-12">
            <SectionHeading
              eyebrow="10 · Overlays & Feedback"
              title="Modal, Drawer & Toast"
              description="Accessible dialogs and slide-over panels with Escape/backdrop support and live notifications."
            />

            <div className="flex flex-wrap gap-3 rounded-card border border-beige bg-pure-white p-6">
              <Button
                variant="primary"
                onClick={() => setIsModalOpen(true)}
                leftIcon={<Sparkles className="h-4 w-4" />}
              >
                Open Modal
              </Button>

              <Button
                variant="secondary"
                onClick={() => setIsRightDrawerOpen(true)}
                leftIcon={<ShoppingBag className="h-4 w-4" />}
              >
                Open Right Drawer
              </Button>

              <Button
                variant="secondary"
                onClick={() => setIsLeftDrawerOpen(true)}
                leftIcon={<Menu className="h-4 w-4" />}
              >
                Open Left Drawer
              </Button>

              <Button
                variant="ghost"
                onClick={() =>
                  toast({
                    variant: "success",
                    title: "Added to Bag (Demo)",
                    description: "Linen Overshirt · Size M · ₹4,999",
                  })
                }
              >
                Success Toast
              </Button>

              <Button
                variant="ghost"
                onClick={() =>
                  toast({
                    variant: "error",
                    title: "PIN Code Unavailable",
                    description: "Please verify your 6-digit delivery PIN.",
                  })
                }
              >
                Error Toast
              </Button>

              <Button
                variant="ghost"
                onClick={() =>
                  toast({
                    variant: "warning",
                    title: "Low Stock Notice",
                    description: "Only 2 pieces remaining in this size.",
                  })
                }
              >
                Warning Toast
              </Button>
            </div>
          </section>
        </main>
      </div>

      {/* Modal Demo */}
      <Modal
        open={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Editorial Size & Care Guide"
        description="Sample dialog demonstrating accessible focus and Escape-key dismissal."
        footer={
          <>
            <Button variant="ghost" onClick={() => setIsModalOpen(false)}>
              Close
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                setIsModalOpen(false);
                toast({
                  variant: "info",
                  title: "Size Guide Acknowledged",
                  description: "Modal confirmed cleanly.",
                });
              }}
            >
              Confirm
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3 text-sm text-charcoal/90">
          <div className="flex items-center justify-between">
            <span className="font-medium">Garment Fit</span>
            <Badge variant="demo">Demo Info</Badge>
          </div>
          <p className="leading-relaxed text-muted-brown">
            Tailored relaxed cut in breathable European flax linen. Machine wash
            cold on gentle cycle and line dry in shade.
          </p>
        </div>
      </Modal>

      {/* Right Drawer Demo */}
      <Drawer
        open={isRightDrawerOpen}
        onClose={() => setIsRightDrawerOpen(false)}
        side="right"
        title="Shopping Bag"
        subtitle="Demo Preview"
        footer={
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted-brown">Estimated Subtotal</span>
              <Price amount={6499} compareAtAmount={8999} size="md" />
            </div>
            <Button
              fullWidth
              variant="primary"
              onClick={() => {
                setIsRightDrawerOpen(false);
                toast({
                  variant: "info",
                  title: "Checkout arrives in Phase 7",
                  description: "Razorpay INR integration is queued next.",
                });
              }}
            >
              Continue (Phase 7)
            </Button>
          </div>
        }
      >
        <div className="flex flex-col gap-4">
          <div className="flex items-center justify-between rounded-editorial border border-beige bg-pure-white p-4">
            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium text-charcoal">
                  Handloom Linen Overshirt
                </span>
                <Badge variant="demo">Demo</Badge>
              </div>
              <span className="text-xs text-muted-brown">
                Sand Beige · Size M · Qty 1
              </span>
            </div>
            <Price amount={6499} size="sm" showDiscount={false} />
          </div>
          <p className="text-xs text-muted-brown">
            Press <kbd className="rounded border border-beige px-1">Esc</kbd> or
            click outside to close this drawer.
          </p>
        </div>
      </Drawer>

      {/* Left Navigation Drawer Demo */}
      <Drawer
        open={isLeftDrawerOpen}
        onClose={() => setIsLeftDrawerOpen(false)}
        side="left"
        size="sm"
        title="Sections"
        subtitle="Design System"
      >
        <nav className="flex flex-col gap-1">
          {SECTION_LINKS.map((item) => (
            <a
              key={item.id}
              href={`#${item.id}`}
              onClick={() => setIsLeftDrawerOpen(false)}
              className="rounded-editorial px-3 py-2.5 text-sm font-medium text-charcoal transition-colors hover:bg-beige/40"
            >
              {item.label}
            </a>
          ))}
        </nav>
      </Drawer>
    </div>
  );
}

function SectionHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
        {eyebrow}
      </span>
      <h2 className="font-display text-2xl font-medium text-charcoal sm:text-3xl">
        {title}
      </h2>
      <p className="text-sm text-muted-brown">{description}</p>
    </div>
  );
}
