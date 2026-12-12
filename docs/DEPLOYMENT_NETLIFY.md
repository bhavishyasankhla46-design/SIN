# VELZORA — Netlify Deployment Guide

VELZORA is configured for Netlify using [netlify.toml](../netlify.toml) and the official **`@netlify/plugin-nextjs`** runtime adapter for Next.js App Router (Server Components, Server Actions, Middleware/Proxy, Route Handlers, Image Optimization, and Node.js Serverless Webhooks).

---

## 1. Repository Configuration Already Included

- **`netlify.toml`**:
  - Build command: `npm run build`
  - Publish directory: `.next`
  - Node.js version: `20`
  - Plugin: `@netlify/plugin-nextjs`
  - HTTP Security Headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin-allow-popups` (keeps Razorpay popups functional), `Strict-Transport-Security`.
- **Webhook Raw Body Safety**:
  - [app/api/webhooks/razorpay/route.ts](../app/api/webhooks/razorpay/route.ts) runs on Next.js App Router's default Node.js runtime (`cacheComponents` enabled) and reads the raw unparsed HTTP payload via `await request.text()` prior to HMAC-SHA256 verification and JSON parsing. On Netlify Next.js App Router route handlers, `request.text()` preserves exact webhook bytes without body-parser re-serialization.

---

## 2. Environment Variables to Configure in Netlify UI

Open **Netlify Dashboard → Site Configuration → Environment Variables** and add:

### Public Variables (`NEXT_PUBLIC_*`)
| Variable | Value / Example | Notes |
| --- | --- | --- |
| `NEXT_PUBLIC_SITE_URL` | `https://your-site.netlify.app` | Must match deployed HTTPS origin for metadata, sitemap, robots, and auth callbacks |
| `NEXT_PUBLIC_SUPABASE_URL` | `https://xxxx.supabase.co` | From Supabase Project Settings → API |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | `eyJ...` | Public anon key safe under Supabase RLS |
| `NEXT_PUBLIC_RAZORPAY_KEY_ID` | `rzp_test_...` | **Test Mode Only** (`rzp_live_*` keys are intentionally blocked in code) |
| `NEXT_PUBLIC_ENABLE_COD` | `true` | Optional (`true` by default) to allow/disable Cash on Delivery |

### Server-Only Secret Variables (Mark **Secret** / Restrict Scopes if desired; NEVER prefix with `NEXT_PUBLIC_`)
| Variable | Notes |
| --- | --- |
| `SUPABASE_SERVICE_ROLE_KEY` | Used strictly in server RPC/admin/webhook routes |
| `RAZORPAY_KEY_SECRET` | Test Mode key secret from Razorpay Dashboard |
| `RAZORPAY_WEBHOOK_SECRET` | Exact webhook signing secret configured in Razorpay Dashboard |

---

## 3. Update External Dashboards After First Deploy

1. **Supabase Auth → URL Configuration**:
   - **Site URL**: `https://your-site.netlify.app`
   - **Redirect URLs**: Add `https://your-site.netlify.app/auth/callback` and `https://your-site.netlify.app/auth/reset-password` (keep `http://localhost:3000/auth/callback` for local work).
2. **Razorpay Dashboard (Test Mode → Webhooks)**:
   - Update webhook target URL to `https://your-site.netlify.app/api/webhooks/razorpay`.
   - Confirm active events: `payment.captured`, `payment.failed`, `refund.created`, `refund.processed`.

---

## 4. Post-Deploy Verification

1. Open `/sitemap.xml` and `/robots.txt` to confirm public indexing rules and dynamic product/category URLs.
2. Inspect response headers via browser DevTools or `curl -I https://your-site.netlify.app` to confirm security headers are applied.
3. Verify `/design-system` returns `404` in production (`NODE_ENV === "production"`).
4. Place one **Test Mode** Razorpay order (`success@razorpay`) and confirm the webhook updates `/order/confirmation/[id]` to **Paid · Webhook Verified**.
5. Verify a normal customer session is redirected away from `/admin`.
