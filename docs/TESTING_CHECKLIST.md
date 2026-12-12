# VELZORA — Complete Pre-Launch Testing Checklist

Run automated checks locally first (`npm.cmd run verify:schemas && npm.cmd run verify:commerce && npm.cmd run verify:checkout && npm.cmd run verify:admin && npm.cmd run verify:launch`), then validate every live workflow once `.env.local` or Netlify environment variables are populated.

---

## 1. Browsing, Search, Filters & PDP
- [ ] Homepage sections render at `375px`, `768px`, and `1440px` without horizontal overflow or console errors
- [ ] All header categories, mega-menu links, and mobile drawer links navigate to working `/category/[slug]` and `/category/[slug]/[subcategory]` pages
- [ ] Header search shows instant suggestions, keyboard arrow navigation, and `/search?q=...` results + clean no-results state
- [ ] Filters (price, brand, category, rating, color, size, availability, discount) and sort options sync cleanly to URL search params
- [ ] Product Detail Page displays gallery thumbnails/zoom, size/color variants, low/out-of-stock states, 6-digit Indian PIN delivery estimate, Demo reviews label, and Product JSON-LD

## 2. Cart & Wishlist Persistence
- [ ] Guest user adds/updates/removes cart items and wishlist items (`localStorage`)
- [ ] Signing in automatically merges guest cart & wishlist items into Supabase Postgres
- [ ] Applying coupons (`VELZORA10`, `VELZORA500`) recalculates subtotal, discount, ₹2,999 shipping threshold, and GST breakdown strictly on server APIs
- [ ] Tampering with client storage price triggers server price-change notice; out-of-stock / >max stock triggers clear blocking/clamping warning

## 3. Authentication, Account & Addresses
- [ ] Register -> verify email -> login -> forgot password -> reset password flow succeeds
- [ ] Customer updates profile name/Indian mobile and password in `/account`
- [ ] Customer creates, edits, sets default, and deletes Indian addresses (28 States + 8 UTs, 6-digit PIN)
- [ ] RLS isolation verified (`npm.cmd run verify:rls`): Customer A cannot query Customer B's profile, addresses, cart, wishlist, orders, or returns

## 4. Checkout & Razorpay Test Mode
- [ ] Missing Razorpay keys safely display **"Payments not configured"** without fake order completion
- [ ] Live `rzp_live_*` key is actively rejected
- [ ] Multi-step checkout validates Step 1–5 forms, Standard vs Express shipping, and COD ₹15,000 limit
- [ ] Razorpay Test Checkout (`success@razorpay`) verifies HMAC callback (`authorized`), does **not** falsely mark order paid prematurely, and transitions to `confirmed` / `captured` with atomic stock decrement once `POST /api/webhooks/razorpay` (`payment.captured`) arrives
- [ ] Duplicate webhook deliveries are ignored idempotently (`webhook_events` table)
- [ ] Failed Razorpay payment or refund restores inventory atomically
- [ ] COD order initializes with `COD - unpaid` and atomically reserves stock

## 5. Customer Orders, Tracking & Support
- [ ] `/orders` lists customer's orders with payment & order badges
- [ ] `/orders/[id]` shows items, HSN/GST summary (`window.print()`), refund status, cancellation request (only while `pending_payment` / `confirmed` / `processing`), and return request (only while `delivered` within 7 days)
- [ ] `/orders/[id]/tracking` renders 9-stage milestone progress & timestamped audit trail
- [ ] `/contact` validates and inserts messages into `public.contact_messages` (rate-limited)
- [ ] `/faq`, `/about`, `/support`, `/policies`, `/privacy-policy`, `/terms`, `/return-refund-policy` load cleanly with visible legal template warnings

## 6. Admin Console & Security
- [ ] Normal `customer` user is blocked from `/admin`, `/api/admin/upload`, and all admin Server Actions (`403` / redirect)
- [ ] Admin user (`role = 'admin'`) views Dashboard KPIs, creates/edits/deletes products + variants, uploads valid JPEG/PNG/WebP images (< 5 MB) to Supabase Storage `product-images` (`.svg`/oversize rejected), manages categories, updates inventory, updates order status (logged to `order_status_history`), processes cancel/return requests, creates/toggles coupons, and updates homepage `promotional_banners`

## 7. Production SEO & Security Headers
- [ ] `/sitemap.xml` includes categories, subcategories, products, and public informational pages
- [ ] `/robots.txt` disallows `/admin`, `/api/`, `/account`, `/checkout`, `/orders`, `/order/`, `/auth/`, `/design-system`
- [ ] `/design-system` returns `404` when `NODE_ENV === "production"`
- [ ] HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`) present on responses
