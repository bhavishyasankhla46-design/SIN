import * as React from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import {
  Boxes,
  FolderTree,
  Image as ImageIcon,
  LayoutDashboard,
  PackageCheck,
  ShieldAlert,
  ShoppingBag,
  Tag,
  Users,
} from "lucide-react";
import { CatalogUnavailableState } from "@/components/product";
import { Badge, Skeleton } from "@/components/ui";
import { AdminAuthError, requireAdminUser } from "@/lib/security/adminAuth";
import { getMissingSupabasePublicVars } from "@/lib/supabase/env";

export const metadata: Metadata = {
  title: {
    default: "Admin Console",
    template: "%s | VELZORA Admin",
  },
  robots: {
    index: false,
    follow: false,
  },
};

const ADMIN_NAV_LINKS = [
  { href: "/admin", label: "Overview", icon: LayoutDashboard },
  { href: "/admin/orders", label: "Orders & Returns", icon: PackageCheck },
  { href: "/admin/products", label: "Products", icon: ShoppingBag },
  { href: "/admin/categories", label: "Categories", icon: FolderTree },
  { href: "/admin/inventory", label: "Inventory", icon: Boxes },
  { href: "/admin/customers", label: "Customers", icon: Users },
  { href: "/admin/coupons", label: "Coupons", icon: Tag },
  { href: "/admin/banners", label: "Promo Banners", icon: ImageIcon },
] as const;

async function AdminAuthShell({ children }: { children: React.ReactNode }) {
  let adminEmail = "";
  try {
    const admin = await requireAdminUser();
    adminEmail = admin.email;
  } catch (err) {
    if (err instanceof AdminAuthError) {
      if (err.statusCode === 503) {
        return (
          <div className="mx-auto max-w-4xl px-4 py-12">
            <CatalogUnavailableState
              title="Admin Console Requires Supabase"
              message={err.message}
              missingVars={getMissingSupabasePublicVars()}
            />
          </div>
        );
      }
      if (err.statusCode === 401) {
        redirect("/auth/login?next=/admin");
      }
      return (
        <div className="mx-auto max-w-2xl px-4 py-16 text-center">
          <div className="flex flex-col items-center gap-4 rounded-card border border-error/40 bg-pure-white p-8">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-error-bg text-error">
              <ShieldAlert className="h-6 w-6" aria-hidden="true" />
            </div>
            <h1 className="font-display text-3xl font-medium text-charcoal">
              403 · Administrator Access Required
            </h1>
            <p className="text-sm text-muted-brown">
              Your account does not hold administrator privileges. See{" "}
              <code>docs/ADMIN_SETUP.md</code> to promote your admin user cleanly
              in Postgres.
            </p>
            <div className="mt-2 flex flex-wrap gap-3">
              <Link
                href="/account"
                className="inline-flex h-10 items-center justify-center rounded-editorial bg-charcoal px-5 text-xs font-medium uppercase tracking-[0.1em] text-warm-white"
              >
                Go to My Account
              </Link>
              <Link
                href="/"
                className="inline-flex h-10 items-center justify-center rounded-editorial border border-beige px-5 text-xs font-medium uppercase tracking-[0.1em] text-charcoal"
              >
                Return Storefront
              </Link>
            </div>
          </div>
        </div>
      );
    }
    throw err;
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-beige pb-5">
        <div>
          <div className="flex items-center gap-2">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              VELZORA Operations
            </p>
            <Badge variant="charcoal" size="sm">
              Admin Verified
            </Badge>
          </div>
          <p className="mt-1 text-xs text-muted-brown">
            Signed in as <strong className="text-charcoal">{adminEmail}</strong>
          </p>
        </div>

        <Link
          href="/"
          className="inline-flex h-9 items-center justify-center rounded-editorial border border-beige bg-pure-white px-4 text-xs font-medium uppercase tracking-[0.1em] text-charcoal hover:border-charcoal"
        >
          View Storefront
        </Link>
      </div>

      {/* Horizontal Nav on mobile/tablet, Sidebar on lg+ */}
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        <aside className="lg:col-span-3">
          <nav
            aria-label="Admin sections"
            className="flex flex-wrap gap-2 lg:sticky lg:top-24 lg:flex-col"
          >
            {ADMIN_NAV_LINKS.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className="inline-flex items-center gap-2.5 rounded-editorial border border-beige bg-pure-white px-3.5 py-2.5 text-xs font-medium uppercase tracking-[0.08em] text-charcoal transition-colors hover:border-charcoal hover:bg-warm-white"
                >
                  <Icon
                    className="h-4 w-4 shrink-0 text-muted-brown"
                    aria-hidden="true"
                  />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </aside>

        <section className="min-w-0 lg:col-span-9">{children}</section>
      </div>
    </div>
  );
}

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <React.Suspense
      fallback={
        <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
          <Skeleton className="h-14 w-64" />
          <div className="mt-6 grid grid-cols-1 gap-8 lg:grid-cols-12">
            <Skeleton className="h-72 lg:col-span-3" rounded="card" />
            <Skeleton className="h-96 lg:col-span-9" rounded="card" />
          </div>
        </div>
      }
    >
      <AdminAuthShell>{children}</AdminAuthShell>
    </React.Suspense>
  );
}
