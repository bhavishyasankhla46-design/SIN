# VELZORA — Razorpay Test Mode & Webhook Setup Guide

> **Test Mode Only Notice:** VELZORA checkout intentionally restricts Razorpay integration to **Test Mode (`rzp_test_*`)**. If a live key (`rzp_live_*`) is placed in `NEXT_PUBLIC_RAZORPAY_KEY_ID`, the server and API refuse order creation cleanly. Do **not** enable Live Mode until you complete your production KYC and go-live verification.

---

## 1. Prerequisites

1. Completed Supabase project setup, schema migrations (`0001_schema.sql` through `0004_checkout_and_payments.sql`), and product seed (`supabase/seed.sql`) — see [SUPABASE_SETUP.md](./SUPABASE_SETUP.md).
2. A Razorpay India account (Switch the top toggle in the Razorpay Dashboard to **Test Mode**).

> Important: Make sure **`supabase/migrations/0004_checkout_and_payments.sql`** has been run in your Supabase SQL Editor before testing checkout or webhooks.

---

## 2. Generate Razorpay Test API Keys

1. Log in to the [Razorpay Dashboard](https://dashboard.razorpay.com/).
2. Ensure the mode switch at the top says **Test Mode**.
3. Go to **Account & Settings → API Keys → Generate Test Key**.
4. Copy **Key ID** (`rzp_test_...`) and **Key Secret**.
5. Add them to your local `.env.local` file (never commit `.env.local`):

```dotenv
# Razorpay Test Mode Only
NEXT_PUBLIC_RAZORPAY_KEY_ID=rzp_test_your_actual_test_key
RAZORPAY_KEY_SECRET=your_actual_test_key_secret
RAZORPAY_WEBHOOK_SECRET=your_webhook_signing_secret

# Optional Cash on Delivery toggle (defaults to true)
NEXT_PUBLIC_ENABLE_COD=true
```

Restart `npm.cmd run dev` after editing `.env.local`.

---

## 3. Configure Webhooks (Source of Truth for Payment Confirmation)

VELZORA **never marks an order `captured` (paid) solely from the browser checkout success callback**. The browser callback (`POST /api/checkout/verify`) verifies the Razorpay HMAC signature and marks the attempt `authorized`, while **Razorpay webhooks (`POST /api/webhooks/razorpay`)** are the authoritative source of truth that:
- Confirms the order (`status = 'confirmed'`, `payment_status = 'captured'`).
- Atomically decrements inventory once (`stock_decremented = true`).
- Records failed payments and restores inventory cleanly on `payment.failed`, `refund.created`, or `refund.processed`.
- Deduplicates repeat webhook deliveries idempotently using `public.webhook_events`.

### A. Testing Locally With a Tunnel

Razorpay's servers cannot deliver webhooks to `http://localhost:3000` directly. Use an HTTPS tunnel while developing locally:

Using **Cloudflare Tunnel** (`cloudflared`):
```powershell
cloudflared tunnel --url http://localhost:3000
```

Or using **ngrok**:
```powershell
ngrok http 3000
```

Copy the generated HTTPS forwarding URL (for example `https://abc123.ngrok-free.app`).

### B. Register the Webhook in Razorpay Dashboard (Test Mode)

1. In Razorpay Dashboard (**Test Mode**), navigate to **Account & Settings → Webhooks → + Add New Webhook**.
2. **Webhook URL**:
   - Local development: `https://<your-tunnel-domain>/api/webhooks/razorpay`
   - Deployed site: `https://<your-site-domain>/api/webhooks/razorpay`
3. **Secret**: Enter a strong random secret string and copy the exact same value into `RAZORPAY_WEBHOOK_SECRET` in `.env.local`.
4. **Active Events** to subscribe to:
   - `payment.captured`
   - `payment.failed`
   - `refund.created`
   - `refund.processed`
5. Save the webhook.

---

## 4. Razorpay Documented Test Mode Instruments

When opening Razorpay Standard Checkout in **Test Mode**, use the test instruments documented by Razorpay (official reference: https://razorpay.com/docs/payments/payments/test-card-details/ and https://razorpay.com/docs/payments/payments/test-upi-details/):

- **Test UPI VPAs**:
  - Success: `success@razorpay`
  - Failure: `failure@razorpay`
- **Test Cards & Netbanking**:
  - In the Test Mode Razorpay popup, choose **Cards** or **Netbanking**; Razorpay's sandbox modal displays simulated **Success** / **Failure** bank authorization screens (and official test card numbers listed on Razorpay's Test Card Details documentation page).
- **Cash on Delivery (COD)**:
  - Controlled in [commerce.ts](../lib/config/commerce.ts) (`COD_CONFIG.enabled`, `maxOrderValue: 15000`, `initialOrderStatus: 'confirmed'`).
  - Initializes the order with payment status **`COD - unpaid`** and decrements stock atomically upon order placement.

---

## 5. Safe Missing-Key Behavior

If Razorpay test keys are missing or incomplete in `.env.local`:
- `GET /api/checkout/config` returns `razorpayConfigured: false`.
- Step 5 (**Payment**) disables UPI, Card, and Netbanking options and shows a **"Payments not configured"** banner listing the missing env vars — never mocking payment success.

---

## 6. Go-Live Checklist (Do Before Enabling Live Mode)

- [ ] Complete Razorpay business KYC activation and verify live webhook endpoint (`https://<production-domain>/api/webhooks/razorpay`).
- [ ] Configure separate **Live Mode** `NEXT_PUBLIC_RAZORPAY_KEY_ID` (`rzp_live_...`), `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` in Netlify Environment Variables (never commit to Git).
- [ ] Update the intentional Test-Mode-only guard in [lib/razorpay/env.ts](../lib/razorpay/env.ts) only when approved to accept `rzp_live_` keys.
- [ ] Verify end-to-end GST tax rules, invoice legal disclosures, refund SLAs, and courier reconciliation with tax/legal counsel.
- [ ] Configure a real transactional email provider (`RESEND_API_KEY` + verified sender domain) inside [lib/notifications/orderConfirmation.ts](../lib/notifications/orderConfirmation.ts).
- [ ] Run a ₹1 live penny test with webhook verification and immediate refund to verify inventory decrement and refund restoration.
