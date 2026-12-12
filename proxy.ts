import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { isSafeRedirectPath } from "@/lib/constants/india";
import { isSupabaseConfigured } from "@/lib/supabase/env";

const PROTECTED_PREFIXES = ["/account", "/orders", "/order", "/admin"];
const ADMIN_PREFIXES = ["/admin", "/api/admin"];
const GUEST_ONLY_PATHS = ["/auth/login", "/auth/register"];

function matchesPrefix(pathname: string, prefixes: string[]): boolean {
  return prefixes.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
}

export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (!isSupabaseConfigured()) {
    return NextResponse.next({ request });
  }

  let response = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!.trim(),
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!.trim(),
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value }) => {
            request.cookies.set(name, value);
          });
          response = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) => {
            response.cookies.set(name, value, options);
          });
        },
      },
    }
  );

  // Validate session with Supabase Auth server (do not rely on getSession() alone)
  const {
    data: { user },
  } = await supabase.auth.getUser();

  const isProtected = matchesPrefix(pathname, PROTECTED_PREFIXES);
  const isAdminRoute = matchesPrefix(pathname, ADMIN_PREFIXES);
  const isGuestOnly = matchesPrefix(pathname, GUEST_ONLY_PATHS);

  if (!user && isAdminRoute && pathname.startsWith("/api/admin")) {
    return NextResponse.json(
      { error: "Authentication required." },
      { status: 401 }
    );
  }

  if (!user && isProtected) {
    const loginUrl = new URL("/auth/login", request.url);
    const nextTarget = `${pathname}${search}`;
    loginUrl.searchParams.set("next", nextTarget);
    const redirectResponse = NextResponse.redirect(loginUrl);
    response.cookies.getAll().forEach((cookie) => {
      redirectResponse.cookies.set(cookie);
    });
    return redirectResponse;
  }

  // Strict server-side admin role verification in middleware for /admin & /api/admin
  if (user && isAdminRoute) {
    const { data: profile } = await supabase
      .from("profiles")
      .select("role")
      .eq("id", user.id)
      .maybeSingle();

    if (profile?.role !== "admin") {
      if (pathname.startsWith("/api/admin")) {
        return NextResponse.json(
          { error: "Forbidden: Administrator privileges required." },
          { status: 403 }
        );
      }
      const deniedUrl = new URL("/account?error=admin_forbidden", request.url);
      const redirectResponse = NextResponse.redirect(deniedUrl);
      response.cookies.getAll().forEach((cookie) => {
        redirectResponse.cookies.set(cookie);
      });
      return redirectResponse;
    }
  }

  if (user && isGuestOnly) {
    const nextTarget = isSafeRedirectPath(
      request.nextUrl.searchParams.get("next")
    );
    const redirectResponse = NextResponse.redirect(
      new URL(nextTarget, request.url)
    );
    response.cookies.getAll().forEach((cookie) => {
      redirectResponse.cookies.set(cookie);
    });
    return redirectResponse;
  }

  return response;
}

export const config = {
  matcher: [
    "/((?!_next/static|_next/image|favicon.ico|icon.svg|images/|brand/|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)",
  ],
};
