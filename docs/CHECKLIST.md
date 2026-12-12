# VELZORA — Development Checklist

> **Project:** VELZORA — *Everything You Love. All in One Place.*
> **Stack:** Next.js (App Router), React, TypeScript, Tailwind CSS, Supabase, Razorpay, Netlify
> **Updated after every milestone.**

---

## Phase 1: Project Foundation & Design System
- [x] Inspect Node.js & package manager environment
- [x] Scaffold Next.js App Router + TypeScript + Tailwind CSS project
- [x] Create project directory structure (`app/`, `components/{ui,layout,product,cart}`, `lib/`, `types/`, `data/`, `hooks/`, `supabase/`, `docs/`)
- [x] Create `docs/CHECKLIST.md` and `.env.example` with placeholders
- [x] Configure editorial palette (`#0B0908`, `#F7F5F1`, `#D9D0C4`, `#8D857A`, `#FFFFFF`), serif + sans fonts (`next/font`), spacing, and radius tokens
- [x] Build reusable UI primitives (`Button`, `Input`, `Select`, `Badge`, `Rating`, `Modal`, `Drawer`, `Skeleton`, `Toast`, `Breadcrumbs`, `Price`)
- [x] Create VELZORA SVG text logo, custom brand symbol, and favicon
- [x] Add dev-only `/design-system` showcase page, pass `tsc`, `eslint`, and `next build`
- [ ] Verify live mobile/tablet/desktop rendering of `/design-system` in Chrome (blocked here: Chrome remote debugging not enabled)

## Phase 2: Database Schema, Supabase Client & Auth Foundation
- [x] Design and write SQL schema (`supabase/migrations/0001_schema.sql`) for all 18 GST/international-ready tables, enums, constraints, and indexes
- [x] Write RLS policies & role-escalation triggers (`0002_rls.sql`), secure atomic inventory/order RPCs (`0003_functions.sql`), and full demo seed (`supabase/seed.sql`)
- [x] Configure browser, server, and server-only admin Supabase clients (`lib/supabase/`), swap `SupabaseCatalogRepository` into `lib/repositories/`, wire missing-env error states, and write `docs/SUPABASE_SETUP.md`
- [x] Build sign-in (`/auth/login`), sign-up (`/auth/register`), forgot/reset password, email verification (`/auth/callback`), and Next.js 16 `proxy.ts` session guard with Zod validation & rate limiting

## Phase 3: Storefront Shell, Navigation & Editorial Homepage
- [x] Build responsive editorial Header (VELZORA logo, category mega-menu, search bar, account, wishlist, bag drawer trigger) and accessible AnnouncementBar
- [x] Build Footer (company info, support, policy links, social links, validated newsletter form with placeholder server action, INR indicator)
- [x] Build editorial Homepage sections (Immersive Hero, Category cards, Trending Products, Special Collections tabs, Promo Banners, Demo Reviews, Newsletter)
- [x] Wire mobile navigation Drawer, Demo ProductCard (wishlist + add to cart), localStorage Bag/Wishlist provider, and global Toast provider

## Phase 4: Product Catalog, Categories, Search & Filtering
- [x] Define typed catalog models (`Category`, `Subcategory`, `Product`, `ProductImage`, `ProductVariant`, `Review`) and clean repository layer in `lib/repositories/`
- [x] Create 76 realistic INR demo products across all 12 categories and subcategories (6–9 per main category, clearly labeled "Demo")
- [x] Build shared `CatalogListingView` template for `/shop`, `/search`, `/category/[slug]`, and `/category/[slug]/[subcategory]` with URL-synced multi-facet filters (price, brand, category, rating, color, size, availability, discount), removable filter chips, mobile bottom-sheet UI, 6 sort modes, Load More pagination, result count, breadcrumbs, empty, and skeleton loading states
- [x] Build Header autocomplete search (products, brands, categories, recent local searches, keyboard navigation) and `/search` results page

## Phase 5: Product Detail Page, Variants, Gallery & Demo Reviews
- [x] Build `/product/[slug]` with responsive thumbnail image gallery, hover zoom, and tap/click lightbox modal
- [x] Implement interactive color & size variant selector, quantity selector, and live stock status (In Stock, Low Stock, Out of Stock)
- [x] Build specifications table, 6-digit Indian PIN code delivery checker (`lib/catalog/delivery.ts`), returns summary, related products, and local recently viewed tracking
- [x] Add Demo reviews section with interactive preview form, Add to Cart / Buy Now / Wishlist actions, per-product SEO metadata, and `Product` JSON-LD structured data

## Phase 6: Shopping Bag, Wishlist & Persistent Cart Sync
- [x] Build cart state hook & context with localStorage persistence + Supabase sync for signed-in users
- [x] Build slide-over `CartDrawer` (`components/cart/`) with quantity controls, item removal, subtotal, and GST/shipping summary
- [x] Build `/cart` full page view and `/wishlist` saved items page
- [x] Handle out-of-stock, quantity limit, and empty-bag states cleanly

## Phase 7: Checkout, Indian Address Validation & Razorpay Integration
- [x] Build `/checkout` with Indian address form (6-digit PIN code, state dropdown, 10-digit mobile validation) and saved address picker
- [x] Implement server-side order creation (`POST /api/checkout/create-order`) calculating totals from authoritative product prices
- [x] Integrate Razorpay Checkout script + server signature verification (`POST /api/checkout/verify`)
- [x] Implement Razorpay webhook handler (`POST /api/webhooks/razorpay`) with raw body HMAC verification & idempotency
- [x] Build `/order/confirmation/[id]` showing real verified order status (no fake confirmations when keys are absent)

## Phase 8: Customer Account, Orders, Invoices & Returns
- [x] Build `/account` dashboard, profile editor (Indian mobile validation), password change, Header account menu, and saved Indian addresses CRUD (28 states + 8 UTs, 6-digit PIN)
- [x] Build `/orders` list, `/orders/[id]` detail page, and `/orders/[id]/tracking` status timeline with payment & refund status
- [x] Generate printable GST-friendly order summary / invoice view (`window.print()`)
- [x] Add order cancellation request (when eligible) and return request (within 7-day window for delivered orders) with validation

## Phase 9: Admin Console (Products, Inventory, Orders & Analytics)
- [x] Protect `/admin` routes, APIs, and Server Actions via multi-layer server role verification (`proxy.ts` + `requireAdminUser()`)
- [x] Build product & variant CRUD with validated Supabase Storage image uploads (`POST /api/admin/upload`) and category/inventory management
- [x] Build order fulfillment management (status audit log, tracking ID, cancel/return processing), coupons, customers, and DB promotional banners
- [x] Add dashboard revenue, order, low-stock metrics, and `docs/ADMIN_SETUP.md`

## Phase 10: SEO, Performance, Security Hardening & Netlify Deployment
- [x] Add dynamic `sitemap.ts`, `robots.ts`, OpenGraph metadata, page titles/descriptions, and Contact/FAQ/Legal template pages (`/contact`, `/faq`, `/privacy-policy`, `/terms`, `/return-refund-policy`)
- [x] Audit accessibility (keyboard nav, focus rings, ARIA accordions/labels, alt text), image optimization (`next/image`), and navigation link integrity
- [x] Verify server/client secret boundaries, rate limiting, security headers, upload sanitization, and Razorpay webhook raw-body runtime handling
- [x] Configure `netlify.toml` (`@netlify/plugin-nextjs`), write `README.md`, `docs/DEPLOYMENT_NETLIFY.md`, `docs/TESTING_CHECKLIST.md`, and pass final lint, typecheck & production build
