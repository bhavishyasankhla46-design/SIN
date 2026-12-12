# VELZORA — Editorial Multi-Category B2C E-Commerce Store

**Tagline:** *Everything You Love. All in One Place.*  
**Market Focus:** India-first (`INR ₹`, 10-digit mobile, 6-digit PIN, 28 Indian States & 8 UTs, GST-ready columns), structured with currency/locale/country hooks for international expansion later.

> **Pre-Launch & Demo Notice:** Demo catalog data is labeled **Demo**. Payment verification restricts Razorpay strictly to **Test Mode (`rzp_test_*`)**. Legal policy templates and GST breakdowns are placeholders requiring qualified legal and tax counsel review before going live.

---

## Tech Stack

- **Framework:** Next.js `16.5.1` (App Router, `cacheComponents`, TypeScript, React 19)
- **Styling:** Tailwind CSS v4 + Editorial Design System (`#0B0908` Charcoal, `#F7F5F1` Warm White, `#D9D0C4` Beige, `#8D857A` Muted Brown, `#FFFFFF` White)
- **Database, Auth & Storage:** Supabase (Auth `@supabase/ssr`, Postgres + RLS, Storage `product-images`)
- **Payments:** Razorpay Test Mode Only + Configurable Cash on Delivery (`COD - unpaid`)
- **Validation:** Zod (shared client & server schemas)
- **Hosting:** Netlify (`@netlify/plugin-nextjs` via `netlify.toml`)

---

## Project Structure

```text
app/
  actions/            # Server Actions (auth, account, contact, newsletter, orders, admin)
  admin/              # Protected Admin Console (dashboard, products, categories, inventory, orders, customers, coupons, banners)
  api/                # REST Route Handlers (auth/me, cart, cart/quote, wishlist, catalog, checkout/*, webhooks/razorpay, admin/upload)
  auth/               # Login, register, forgot/reset password, OAuth callback
  cart/               # Full shopping bag page
  category/           # Dynamic category & subcategory listings (/category/[slug]/[subcategory])
  checkout/           # 6-step checkout flow with Indian address validation & Razorpay Test Mode
  contact/ faq/ about/ support/ policies/ privacy-policy/ terms/ return-refund-policy/
  order/confirmation/ # Real DB & webhook-backed order confirmation page
  orders/             # Customer order history, detail view, GST print summary, 9-stage timeline, cancel/return requests
  product/[slug]/     # PDP with gallery zoom, variants, PIN estimator, reviews, JSON-LD
  search/ shop/ wishlist/ design-system/
  sitemap.ts          # Dynamic XML sitemap (static pages, categories, subcategories, products)
  robots.ts           # Crawler directives blocking /admin, /api, /account, /checkout, /orders
components/           # ui/, layout/, home/, product/, cart/, account/, auth/, checkout/, orders/, admin/, support/, legal/
data/                 # Navigation, seed categories, demo product catalog & site tokens
docs/                 # Setup, Razorpay Test Mode, Admin Role, Netlify Deployment & Testing checklists
lib/                  # cart/, config/, constants/, notifications/, orders/, razorpay/, repositories/, security/, supabase/, validation/
scripts/              # Automated unit & security boundary checks (verify:schemas, verify:commerce, verify:checkout, verify:admin, verify:launch, verify:rls)
supabase/             # migrations/ (0001..0006 SQL), seed.sql
types/                # Strict TypeScript definitions
```

---

## Local Development Setup

### 1. Prerequisites
- Node.js `>= 20` and `npm`
- A free [Supabase](https://supabase.com) project
- A [Razorpay India](https://razorpay.com) account in **Test Mode**

### 2. Install & Configure Environment
```powershell
npm.cmd install
Copy-Item .env.example .env.local
```

Fill in `.env.local` using your project dashboard values:
- `NEXT_PUBLIC_SITE_URL` (`http://localhost:3000` locally)
- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY` *(server-only; never expose publicly)*
- `NEXT_PUBLIC_RAZORPAY_KEY_ID` *(must start with `rzp_test_`)*
- `RAZORPAY_KEY_SECRET` *(server-only)*
- `RAZORPAY_WEBHOOK_SECRET` *(server-only)*

### 3. Initialize Supabase Database & Storage
Run every SQL migration in [supabase/migrations/](supabase/migrations/) **in order** (`0001_schema.sql` → `0006_contact_messages.sql`), then execute [supabase/seed.sql](supabase/seed.sql), and create Storage buckets (`product-images` & `return-evidence`).  
Detailed instructions: [docs/SUPABASE_SETUP.md](docs/SUPABASE_SETUP.md)

### 4. Promote Your Admin Account
Register at `/auth/register`, then run the admin promotion SQL in [docs/ADMIN_SETUP.md](docs/ADMIN_SETUP.md).

### 5. Run Locally & Verify
```powershell
npm.cmd run dev
```

Automated check commands:
```powershell
npm.cmd run verify:schemas
npm.cmd run verify:commerce
npm.cmd run verify:checkout
npm.cmd run verify:admin
npm.cmd run verify:launch
npx.cmd tsc --noEmit
npm.cmd run lint
npm.cmd run build
```

---

## Documentation Index

- [Development Checklist](docs/CHECKLIST.md)
- [Supabase Setup & RLS Guide](docs/SUPABASE_SETUP.md)
- [Razorpay Test Mode & Webhook Guide](docs/RAZORPAY_SETUP.md)
- [Admin Promotion & Role Verification](docs/ADMIN_SETUP.md)
- [Netlify Deployment Guide](docs/DEPLOYMENT_NETLIFY.md)
- [End-to-End Testing Checklist](docs/TESTING_CHECKLIST.md)
