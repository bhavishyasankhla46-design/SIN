"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogOut, MapPin, Package, ShieldCheck, Shield, User, UserPlus } from "lucide-react";
import { logoutAction } from "@/app/actions/auth";
import { cn } from "@/lib/utils";

interface SessionUser {
  id: string;
  email: string;
  fullName: string;
  role: string;
}

export function HeaderAccountMenu() {
  const pathname = usePathname();
  const containerRef = React.useRef<HTMLDivElement>(null);
  const [isOpen, setIsOpen] = React.useState(false);
  const [user, setUser] = React.useState<SessionUser | null>(null);

  React.useEffect(() => {
    const controller = new AbortController();
    fetch("/api/auth/me", { signal: controller.signal })
      .then((res) => res.json())
      .then((data: { user?: SessionUser | null }) => {
        setUser(data.user ?? null);
      })
      .catch(() => {
        // Ignore abort errors
      });
    return () => controller.abort();
  }, [pathname]);

  React.useEffect(() => {
    const onMouseDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setIsOpen(false);
    };
    document.addEventListener("mousedown", onMouseDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onMouseDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const initials = React.useMemo(() => {
    if (!user) return "";
    const source = user.fullName?.trim() || user.email;
    const parts = source.split(/[\s@]+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
    }
    return source.slice(0, 2).toUpperCase();
  }, [user]);

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        aria-haspopup="menu"
        aria-label={
          user
            ? `Account menu (${user.fullName || user.email})`
            : "Account menu (Sign in)"
        }
        className={cn(
          "relative inline-flex h-9 w-9 sm:h-10 sm:w-10 cursor-pointer items-center justify-center rounded-editorial transition-colors",
          user
            ? "bg-charcoal text-warm-white hover:bg-charcoal/90"
            : "text-charcoal hover:bg-beige/40"
        )}
      >
        {user ? (
          <span className="text-[11px] font-semibold tracking-wider">
            {initials}
          </span>
        ) : (
          <User className="h-4.5 w-4.5" aria-hidden="true" />
        )}
      </button>

      {isOpen && (
        <div
          role="menu"
          className="absolute right-0 top-full z-50 mt-2 w-64 rounded-card border border-beige bg-pure-white p-2 shadow-elevated"
        >
          {user ? (
            <>
              <div className="border-b border-beige/70 px-3 py-2.5">
                <p className="truncate text-sm font-medium text-charcoal">
                  {user.fullName || "VELZORA Member"}
                </p>
                <p className="truncate text-xs text-muted-brown">
                  {user.email}
                </p>
              </div>

              <div className="flex flex-col gap-0.5 py-1.5">
                <Link
                  href="/account"
                  role="menuitem"
                  onClick={() => setIsOpen(false)}
                  className="flex items-center gap-2.5 rounded-editorial px-3 py-2 text-xs font-medium text-charcoal hover:bg-beige/40"
                >
                  <ShieldCheck className="h-3.5 w-3.5 text-muted-brown" />
                  <span>My Account & Settings</span>
                </Link>
                <Link
                  href="/orders"
                  role="menuitem"
                  onClick={() => setIsOpen(false)}
                  className="flex items-center gap-2.5 rounded-editorial px-3 py-2 text-xs font-medium text-charcoal hover:bg-beige/40"
                >
                  <Package className="h-3.5 w-3.5 text-muted-brown" />
                  <span>My Orders & Tracking</span>
                </Link>
                <Link
                  href="/account#addresses"
                  role="menuitem"
                  onClick={() => setIsOpen(false)}
                  className="flex items-center gap-2.5 rounded-editorial px-3 py-2 text-xs font-medium text-charcoal hover:bg-beige/40"
                >
                  <MapPin className="h-3.5 w-3.5 text-muted-brown" />
                  <span>Saved Addresses</span>
                </Link>
                {user.role === "admin" && (
                  <Link
                    href="/admin"
                    role="menuitem"
                    onClick={() => setIsOpen(false)}
                    className="flex items-center gap-2.5 rounded-editorial bg-warm-white px-3 py-2 text-xs font-semibold text-charcoal hover:bg-beige/50"
                  >
                    <Shield className="h-3.5 w-3.5 text-charcoal" />
                    <span>Admin Console</span>
                  </Link>
                )}
              </div>

              <div className="border-t border-beige/70 pt-1.5">
                <form action={logoutAction}>
                  <button
                    type="submit"
                    role="menuitem"
                    className="flex w-full cursor-pointer items-center gap-2.5 rounded-editorial px-3 py-2 text-left text-xs font-medium text-error hover:bg-error-bg/60"
                  >
                    <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Sign Out</span>
                  </button>
                </form>
              </div>
            </>
          ) : (
            <div className="flex flex-col gap-1 py-1">
              <div className="px-3 py-1.5">
                <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                  Customer Account
                </p>
              </div>
              <Link
                href="/auth/login"
                role="menuitem"
                onClick={() => setIsOpen(false)}
                className="flex items-center gap-2.5 rounded-editorial px-3 py-2 text-xs font-medium text-charcoal hover:bg-beige/40"
              >
                <User className="h-3.5 w-3.5 text-muted-brown" />
                <span>Sign In</span>
              </Link>
              <Link
                href="/auth/register"
                role="menuitem"
                onClick={() => setIsOpen(false)}
                className="flex items-center gap-2.5 rounded-editorial px-3 py-2 text-xs font-medium text-charcoal hover:bg-beige/40"
              >
                <UserPlus className="h-3.5 w-3.5 text-muted-brown" />
                <span>Create Account</span>
              </Link>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
