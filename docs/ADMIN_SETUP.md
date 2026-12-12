# VELZORA — Administrator Setup & Role Security Verification

> **Security Model:** VELZORA enforces administrator access at **four layers**:
> 1. **Database Trigger & RLS (`0002_rls.sql`)**: Every new signup defaults to `role = 'customer'`. Any client attempt to change `profiles.role` without already being an admin raises `Forbidden: role changes require administrator privileges.`
> 2. **Next.js Middleware (`proxy.ts`)**: Unauthenticated visitors to `/admin/*` are redirected to `/auth/login`; authenticated non-admins are redirected cleanly away (and receive `403 Forbidden` on `/api/admin/*`).
> 3. **Server Components & Layout (`app/admin/layout.tsx` + every `app/admin/**/page.tsx`)**: Calls `await requireAdminUser()` before rendering or querying any admin data.
> 4. **Every Admin Server Action & API Route (`app/actions/admin.ts`, `app/api/admin/upload/route.ts`)**: Independently calls `await requireAdminUser()` before performing any database write or Storage upload.

---

## 1. Prerequisites

1. Run all SQL migrations in order (`0001_schema.sql` through **`0005_orders_admin_and_banners.sql`**) in your Supabase SQL Editor.
2. Create the **`product-images`** Storage bucket (see [SUPABASE_SETUP.md](./SUPABASE_SETUP.md#5-create-storage-buckets)) so `/admin/products` and `/admin/banners` can upload JPEG/PNG/WebP assets.

---

## 2. Register & Promote Your First Administrator Safely

1. Start the app (`npm.cmd run dev`) and register your own account at `/auth/register` (or use an account you already verified).
2. Confirm email verification is complete in Supabase Auth.
3. Open your Supabase Dashboard → **SQL Editor → New Query** and run:

```sql
-- Promote a specific registered user to admin
UPDATE public.profiles
SET role = 'admin'
WHERE lower(email) = lower('your-admin-email@example.com');

-- Verify promotion succeeded
SELECT id, email, full_name, role, created_at
FROM public.profiles
WHERE lower(email) = lower('your-admin-email@example.com');
```

> Why this is safe: Supabase SQL Editor executes with database owner privileges, bypassing the client-facing `protect_profile_role()` non-admin block. Regular users calling the Supabase API from a browser or forged HTTP request cannot promote themselves.

4. Sign out and sign back in at `/auth/login`, then open **`/admin`** or click **Admin Console** inside the Header Account Menu.

---

## 3. Verifying Normal Customers Cannot Access `/admin`

Always verify negative authorization with a second **standard customer account** (`role = 'customer'`):

### A. Middleware & UI Route Check
1. Sign in with a normal `customer` account.
2. Navigate directly to **`http://localhost:3000/admin`**, **`/admin/orders`**, or **`/admin/products`**.
3. Expected result: `proxy.ts` immediately redirects to `/account?error=admin_forbidden` (and direct server rendering via `requireAdminUser()` blocks with `403`).

### B. Storage Upload API Check
With a customer session cookie or unauthenticated request:
```bash
curl -i -X POST http://localhost:3000/api/admin/upload
```
Expected HTTP status:
- Unauthenticated: **`401 Unauthorized`**
- Authenticated `customer`: **`403 Forbidden`**

### C. Self-Escalation Check
In browser DevTools while signed in as a `customer`, attempting:
```js
await supabase.from('profiles').update({ role: 'admin' }).eq('id', myUserId);
```
will fail cleanly at Postgres due to the `trg_protect_profile_role` trigger and RLS `WITH CHECK (role = 'customer')` policy.

### D. Automated Code & Guard Verification
Run the repository security test script:
```powershell
npm.cmd run verify:admin
```
This verifies route protection, order cancellation/return window enforcement, image upload MIME/size/path-traversal guards, and confirms every `/admin` page, `/api/admin` endpoint, and admin Server Action enforces `requireAdminUser()`.
