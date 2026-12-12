import { NextResponse } from "next/server";
import { z } from "zod";
import { computeServerCartQuote } from "@/lib/cart/serverPricing";
import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";

const quoteRequestSchema = z.object({
  items: z
    .array(
      z.object({
        productId: z.string().optional(),
        variantId: z.string().optional(),
        quantity: z.number().int().min(1).max(20),
        expectedPrice: z.number().nonnegative().optional(),
      })
    )
    .max(50),
  couponCode: z.string().max(40).nullable().optional(),
  shippingMethod: z.enum(["standard", "express"]).optional(),
});

/**
 * Authoritative server-side quote endpoint for guest carts.
 * Re-fetches prices, stock, and coupon rules from Postgres; never trusts client prices.
 */
export async function POST(request: Request) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      {
        configured: false,
        error:
          "Supabase is not configured. Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY to .env.local.",
      },
      { status: 503 }
    );
  }

  try {
    const ip = await getClientIp();
    const limit = checkRateLimit(`cart_quote:${ip}`, {
      maxRequests: 60,
      windowMs: 60_000,
    });
    if (!limit.allowed) {
      return NextResponse.json(
        { error: formatRetryAfterMessage(limit.retryAfterSeconds) },
        { status: 429 }
      );
    }

    const body = (await request.json()) as unknown;
    const parsed = quoteRequestSchema.safeParse(body);
    if (!parsed.success) {
      return NextResponse.json(
        { error: "Invalid cart quote payload." },
        { status: 400 }
      );
    }

    const quote = await computeServerCartQuote(
      parsed.data.items,
      parsed.data.couponCode,
      parsed.data.shippingMethod ?? "standard"
    );

    return NextResponse.json({ configured: true, quote });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      { error: "Unable to calculate cart quote." },
      { status: 500 }
    );
  }
}
