# VELZORA — Supabase Setup & Verification Guide

This guide walks through creating your Supabase project, applying the database migrations and demo seed data, setting up Storage buckets, configuring `.env.local`, and verifying Row Level Security (RLS).

> **Note:** Until you configure `.env.local` with real Supabase credentials, VELZORA will display an explicit **"Supabase Database Not Connected"** state rather than fabricating database responses.

---

## 1. Create a Supabase Project

1. Sign in to [https://supabase.com/dashboard](https://supabase.com/dashboard) and click **New Project**.
2. Choose your organization and enter:
   - **Project name:** `velzora-prod` (or `velzora-dev`)
   - **Database Password:** generate a strong password and store it in your password manager.
   - **Region:** **South Asia (Mumbai — `ap-south-1`)** recommended for lowest latency across India.
3. Wait ~2 minutes for provisioning to finish.

---

## 2. Configure `.env.local`

1. Copy `.env.example` to `.env.local` in the project root:
   ```bash
   cp .env.example .env.local
   ```
   *(On Windows PowerShell: `Copy-Item .env.example .env.local`)*

2. Open **Project Settings → API** in the Supabase Dashboard and copy:
   - **Project URL** → `NEXT_PUBLIC_SUPABASE_URL`
   - **anon / public key** → `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - **service_role / secret key** → `SUPABASE_SERVICE_ROLE_KEY`

3. Your `.env.local` should contain:
   ```env
   NEXT_PUBLIC_SITE_URL=http://localhost:3000

   NEXT_PUBLIC_SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
   NEXT_PUBLIC_SUPABASE_ANON_KEY=YOUR_SUPABASE_ANON_KEY
   SUPABASE_SERVICE_ROLE_KEY=YOUR_SUPABASE_SERVICE_ROLE_KEY
   ```

> **Security Warning:** `SUPABASE_SERVICE_ROLE_KEY` bypasses all RLS policies. Never prefix it with `NEXT_PUBLIC_`, never commit `.env.local`, and never import `lib/supabase/admin.ts` in Client Components.

---

## 3. Run Database Migrations

Run the three SQL files in `supabase/migrations/` **in exact numerical order**:

### Option A: Supabase Dashboard SQL Editor (Simplest)
1. Open **SQL Editor → New Query** in your Supabase Dashboard.
2. Paste and run the full contents of:
   1. `supabase/migrations/0001_schema.sql` *(enums, 18 GST/international-ready tables, FKs, indexes, triggers)*
   2. `supabase/migrations/0002_rls.sql` *(enables RLS on all 18 tables, signup profile trigger, role-escalation protection trigger, and policies)*
   3. `supabase/migrations/0003_functions.sql` *(atomic stock decrement/restore and authoritative `create_order_atomic` RPC)*

### Option B: Supabase CLI
```bash
supabase login
supabase link --project-ref YOUR_PROJECT_REF
supabase db push
```

---

## 4. Seed the Demo Catalog

1. Open **SQL Editor → New Query** in the Supabase Dashboard.
2. Paste and execute `supabase/seed.sql`.
3. Verify row counts in **Table Editor** (or SQL Editor):
   ```sql
   SELECT count(*) FILTER (WHERE parent_id IS NULL) AS main_categories,
          count(*) FILTER (WHERE parent_id IS NOT NULL) AS subcategories
   FROM public.categories;
   -- Expected: 12 main_categories, 69 subcategories

   SELECT count(*) AS demo_products FROM public.products WHERE is_demo = true;
   -- Expected: 76 demo_products
   ```

---

## 5. Create Storage Buckets

In **Storage → Buckets** (or SQL Editor), create:

1. **`product-images`** (Public read for active storefront assets, admin-only uploads/deletes):
   ```sql
   INSERT INTO storage.buckets (id, name, public)
   VALUES ('product-images', 'product-images', true)
   ON CONFLICT (id) DO NOTHING;

   CREATE POLICY "Public read product images"
     ON storage.objects FOR SELECT
     USING (bucket_id = 'product-images');

   CREATE POLICY "Admins upload product images"
     ON storage.objects FOR INSERT
     WITH CHECK (bucket_id = 'product-images' AND public.is_admin());

   CREATE POLICY "Admins update product images"
     ON storage.objects FOR UPDATE
     USING (bucket_id = 'product-images' AND public.is_admin());

   CREATE POLICY "Admins delete product images"
     ON storage.objects FOR DELETE
     USING (bucket_id = 'product-images' AND public.is_admin());
   ```

2. **`return-evidence`** (Private bucket for customer return photos, owner + admin access):
   ```sql
   INSERT INTO storage.buckets (id, name, public)
   VALUES ('return-evidence', 'return-evidence', false)
   ON CONFLICT (id) DO NOTHING;

   CREATE POLICY "Users upload own return evidence"
     ON storage.objects FOR INSERT
     WITH CHECK (
       bucket_id = 'return-evidence'
       AND auth.uid()::text = (storage.foldername(name))[1]
     );

   CREATE POLICY "Users and admins view return evidence"
     ON storage.objects FOR SELECT
     USING (
       bucket_id = 'return-evidence'
       AND (
         auth.uid()::text = (storage.foldername(name))[1]
         OR public.is_admin()
       )
     );
   ```

---

## 6. Promote Your First Admin User

All new signups automatically receive `role = 'customer'` via the `on_auth_user_created` trigger. To grant admin access to your own account after signing up:

```sql
UPDATE public.profiles
SET role = 'admin'
WHERE email = 'you@example.com';
```

*(Only runs in the Supabase SQL Editor / postgres superuser context — non-admins cannot update `role` via the API because of `trg_protect_profile_role`.)*

---

## 7. Verify Row Level Security (RLS)

Run these checks to confirm your policies behave as designed:

1. **Public active catalog vs inactive items:**
   - Using the `anon` key (or app `/shop`), `SELECT * FROM public.products WHERE is_active = true` returns the 76 seeded demo items.
   - Setting `is_active = false` on a product hides it immediately from anonymous/customer queries while keeping it visible to `admin`.

2. **Newsletter insert-only privacy:**
   - Submitting the homepage/footer newsletter form inserts a row into `public.newsletter_subscribers`.
   - Querying `newsletter_subscribers` with the `anon` or a `customer` JWT returns `0` rows (only `admin` or `service_role` can read subscriber emails).

3. **Role self-assignment protection:**
   - Test with a `customer` JWT: attempting `supabase.from('profiles').update({ role: 'admin' }).eq('id', user.id)` fails with `"Forbidden: role changes require administrator privileges."`.

4. **Customer data isolation:**
   - Verify with two test users (`User A` and `User B`) that `User A` cannot `SELECT` or `UPDATE` `User B`'s rows in `addresses`, `carts`, `wishlists`, `orders`, `payments`, or `returns`.

5. **Atomic stock decrement test (SQL Editor):**
   ```sql
   SELECT public.decrement_inventory_atomic(
     (SELECT id FROM public.product_variants WHERE sku = 'VLZ-MEN-OVR-S'),
     1
   );
   -- Then restore it back:
   SELECT public.restore_inventory_atomic(
     (SELECT id FROM public.product_variants WHERE sku = 'VLZ-MEN-OVR-S'),
     1
   );
   ```

6. **Automated Customer RLS Isolation Test Script:**
   Once `.env.local` is configured and migrations are applied, run:
   ```bash
   npm run verify:rls
   ```
   This script creates two temporary test customers (`Customer A` and `Customer B`), proves `Customer B` cannot read/update/delete `Customer A`'s `addresses` or `profiles`, proves `Customer B` cannot self-escalate `role = 'admin'`, and cleans up the test accounts.

---

## 8. Configure Authentication (Dashboard Settings)

In **Authentication → URL Configuration** in your Supabase Dashboard:

1. **Site URL:**
   - Local development: `http://localhost:3000`
   - Production (Netlify): `https://your-velzora-domain.com`

2. **Additional Redirect URLs (add all applicable URLs):**
   - `http://localhost:3000/auth/callback`
   - `http://localhost:3000/auth/callback?next=/account`
   - `http://localhost:3000/auth/callback?next=/auth/reset-password`
   - `https://your-velzora-domain.com/auth/callback`
   - `https://your-velzora-domain.com/auth/callback?**`

3. **Authentication → Providers → Email:**
   - Enable **Email** provider.
   - Enable **Confirm email** (so registration requires email verification).
   - Keep **Minimum password length** at `8` or higher (matches VELZORA Zod schemas).

4. **Authentication → Email Templates:**
   - **Confirm signup:** Ensure link uses `{{ .SiteURL }}/auth/callback?token_hash={{ .TokenHash }}&type=signup&next=/account` (or standard `{{ .ConfirmationURL }}` which forwards to `emailRedirectTo`).
   - **Reset password:** Ensure link uses `{{ .SiteURL }}/auth/callback?token_hash={{ .TokenHash }}&type=recovery&next=/auth/reset-password` (or `{{ .ConfirmationURL }}`).
   - Optionally customize sender name to `VELZORA` and add your custom SMTP under **Project Settings → Auth → SMTP Settings** for production deliverability.
