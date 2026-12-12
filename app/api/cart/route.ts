import { NextResponse } from "next/server";
import { z } from "zod";
import {
  computeServerCartQuote,
  type RawCartLineInput,
} from "@/lib/cart/serverPricing";
import { CART_LIMITS } from "@/lib/config/commerce";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const cartActionSchema = z.discriminatedUnion("action", [
  z.object({
    action: z.literal("add"),
    productId: z.string().uuid(),
    variantId: z.string().uuid(),
    quantity: z.number().int().min(1).max(CART_LIMITS.maxQuantityPerVariant),
    couponCode: z.string().max(40).nullable().optional(),
  }),
  z.object({
    action: z.literal("update"),
    variantId: z.string().uuid(),
    quantity: z.number().int().min(0).max(CART_LIMITS.maxQuantityPerVariant),
    couponCode: z.string().max(40).nullable().optional(),
  }),
  z.object({
    action: z.literal("remove"),
    variantId: z.string().uuid(),
    couponCode: z.string().max(40).nullable().optional(),
  }),
  z.object({
    action: z.literal("changeVariant"),
    productId: z.string().uuid(),
    oldVariantId: z.string().uuid(),
    newVariantId: z.string().uuid(),
    couponCode: z.string().max(40).nullable().optional(),
  }),
  z.object({
    action: z.literal("merge"),
    guestItems: z
      .array(
        z.object({
          productId: z.string().min(1),
          variantId: z.string().optional(),
          quantity: z.number().int().min(1).max(20),
          expectedPrice: z.number().nonnegative().optional(),
        })
      )
      .max(50),
    couponCode: z.string().max(40).nullable().optional(),
  }),
  z.object({
    action: z.literal("clear"),
  }),
  z.object({
    action: z.literal("quote"),
    couponCode: z.string().max(40).nullable().optional(),
    shippingMethod: z.enum(["standard", "express"]).optional(),
  }),
]);

async function getOrCreateCartId(
  supabase: Awaited<ReturnType<typeof createSupabaseServerClient>>,
  userId: string
): Promise<string> {
  const { data: existing } = await supabase
    .from("carts")
    .select("id")
    .eq("user_id", userId)
    .maybeSingle();

  if (existing?.id) return existing.id;

  const { data: created, error } = await supabase
    .from("carts")
    .insert({ user_id: userId, currency: "INR", locale: "en-IN" })
    .select("id")
    .single();

  if (error || !created) {
    throw new Error(error?.message ?? "Failed to initialize customer cart.");
  }

  return created.id;
}

async function fetchUserCartQuote(
  supabase: Awaited<ReturnType<typeof createSupabaseServerClient>>,
  cartId: string,
  couponCode?: string | null,
  expectedPriceByVariant?: Map<string, number>,
  shippingMethod: "standard" | "express" = "standard"
) {
  const { data: rows, error } = await supabase
    .from("cart_items")
    .select("product_id, variant_id, quantity")
    .eq("cart_id", cartId)
    .order("created_at", { ascending: true });

  if (error) {
    throw new Error(`Failed to read cart items: ${error.message}`);
  }

  const rawLines: RawCartLineInput[] = (rows ?? []).map((row) => ({
    productId: row.product_id,
    variantId: row.variant_id,
    quantity: row.quantity,
    expectedPrice: expectedPriceByVariant?.get(row.variant_id),
  }));

  return computeServerCartQuote(rawLines, couponCode, shippingMethod);
}

export async function GET(request: Request) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      { configured: false, authenticated: false },
      { status: 503 }
    );
  }

  try {
    const { searchParams } = new URL(request.url);
    const couponCode = searchParams.get("coupon");
    const rawShippingMethod = searchParams.get("shippingMethod");
    const shippingMethod =
      rawShippingMethod === "express" ? "express" : "standard";

    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();

    if (!user) {
      return NextResponse.json({ configured: true, authenticated: false });
    }

    const cartId = await getOrCreateCartId(supabase, user.id);
    const quote = await fetchUserCartQuote(
      supabase,
      cartId,
      couponCode,
      undefined,
      shippingMethod
    );

    return NextResponse.json({
      configured: true,
      authenticated: true,
      quote,
    });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      {
        error:
          err instanceof Error ? err.message : "Failed to load customer cart.",
      },
      { status: 500 }
    );
  }
}

export async function POST(request: Request) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      { configured: false, error: "Supabase is not configured." },
      { status: 503 }
    );
  }

  try {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();

    if (!user) {
      return NextResponse.json(
        { error: "Authentication required for account cart sync." },
        { status: 401 }
      );
    }

    const body = (await request.json()) as unknown;
    const parsed = cartActionSchema.safeParse(body);
    if (!parsed.success) {
      return NextResponse.json(
        { error: "Invalid cart action payload." },
        { status: 400 }
      );
    }

    const cartId = await getOrCreateCartId(supabase, user.id);
    const payload = parsed.data;
    const mergeNotices: string[] = [];
    const expectedPriceMap = new Map<string, number>();

    if (payload.action === "add") {
      // Verify variant stock on server before inserting
      const { data: variantRow } = await supabase
        .from("product_variants")
        .select("id, product_id, is_active, inventory(quantity)")
        .eq("id", payload.variantId)
        .eq("product_id", payload.productId)
        .maybeSingle();

      const inv = Array.isArray(variantRow?.inventory)
        ? variantRow?.inventory[0]
        : variantRow?.inventory;
      const stock = inv?.quantity ?? 0;

      if (!variantRow || !variantRow.is_active || stock <= 0) {
        const quote = await fetchUserCartQuote(
          supabase,
          cartId,
          payload.couponCode
        );
        return NextResponse.json(
          {
            configured: true,
            authenticated: true,
            error: "This option is currently out of stock.",
            quote,
          },
          { status: 409 }
        );
      }

      const { data: existing } = await supabase
        .from("cart_items")
        .select("id, quantity")
        .eq("cart_id", cartId)
        .eq("variant_id", payload.variantId)
        .maybeSingle();

      const nextQty = Math.min(
        CART_LIMITS.maxQuantityPerVariant,
        stock,
        (existing?.quantity ?? 0) + payload.quantity
      );

      if (existing) {
        await supabase
          .from("cart_items")
          .update({ quantity: nextQty })
          .eq("id", existing.id);
      } else {
        await supabase.from("cart_items").insert({
          cart_id: cartId,
          product_id: payload.productId,
          variant_id: payload.variantId,
          quantity: nextQty,
        });
      }
    } else if (payload.action === "update") {
      if (payload.quantity <= 0) {
        await supabase
          .from("cart_items")
          .delete()
          .eq("cart_id", cartId)
          .eq("variant_id", payload.variantId);
      } else {
        const { data: variantRow } = await supabase
          .from("product_variants")
          .select("id, inventory(quantity)")
          .eq("id", payload.variantId)
          .maybeSingle();

        const inv = Array.isArray(variantRow?.inventory)
          ? variantRow?.inventory[0]
          : variantRow?.inventory;
        const stock = inv?.quantity ?? 0;

        if (stock <= 0) {
          mergeNotices.push("Selected option is currently out of stock.");
        } else {
          const clamped = Math.min(
            CART_LIMITS.maxQuantityPerVariant,
            stock,
            payload.quantity
          );
          if (clamped < payload.quantity) {
            mergeNotices.push(`Only ${stock} available in stock.`);
          }
          await supabase
            .from("cart_items")
            .update({ quantity: clamped })
            .eq("cart_id", cartId)
            .eq("variant_id", payload.variantId);
        }
      }
    } else if (payload.action === "remove") {
      await supabase
        .from("cart_items")
        .delete()
        .eq("cart_id", cartId)
        .eq("variant_id", payload.variantId);
    } else if (payload.action === "changeVariant") {
      const { data: oldRow } = await supabase
        .from("cart_items")
        .select("id, quantity")
        .eq("cart_id", cartId)
        .eq("variant_id", payload.oldVariantId)
        .maybeSingle();

      if (oldRow) {
        const { data: targetVar } = await supabase
          .from("product_variants")
          .select("id, is_active, inventory(quantity)")
          .eq("id", payload.newVariantId)
          .eq("product_id", payload.productId)
          .maybeSingle();

        const inv = Array.isArray(targetVar?.inventory)
          ? targetVar?.inventory[0]
          : targetVar?.inventory;
        const stock = inv?.quantity ?? 0;

        if (!targetVar || !targetVar.is_active || stock <= 0) {
          mergeNotices.push("Requested option is out of stock.");
        } else {
          const { data: existingTarget } = await supabase
            .from("cart_items")
            .select("id, quantity")
            .eq("cart_id", cartId)
            .eq("variant_id", payload.newVariantId)
            .maybeSingle();

          const mergedQty = Math.min(
            CART_LIMITS.maxQuantityPerVariant,
            stock,
            oldRow.quantity + (existingTarget?.quantity ?? 0)
          );

          await supabase.from("cart_items").delete().eq("id", oldRow.id);

          if (existingTarget) {
            await supabase
              .from("cart_items")
              .update({ quantity: mergedQty })
              .eq("id", existingTarget.id);
          } else {
            await supabase.from("cart_items").insert({
              cart_id: cartId,
              product_id: payload.productId,
              variant_id: payload.newVariantId,
              quantity: mergedQty,
            });
          }
        }
      }
    } else if (payload.action === "merge") {
      // Validate guest items against DB first
      const guestQuote = await computeServerCartQuote(payload.guestItems);
      for (const notice of guestQuote.notices) {
        mergeNotices.push(notice);
      }

      const { data: existingRows } = await supabase
        .from("cart_items")
        .select("id, variant_id, quantity")
        .eq("cart_id", cartId);

      const existingByVariant = new Map(
        (existingRows ?? []).map((r) => [r.variant_id, r])
      );

      for (const item of guestQuote.items) {
        if (!item.variantId || item.availableStock <= 0) continue;
        if (item.issue?.previousPrice !== undefined) {
          expectedPriceMap.set(item.variantId, item.issue.previousPrice);
        }

        const existing = existingByVariant.get(item.variantId);
        const mergedQty = Math.min(
          CART_LIMITS.maxQuantityPerVariant,
          item.availableStock,
          (existing?.quantity ?? 0) + item.quantity
        );

        if (existing) {
          await supabase
            .from("cart_items")
            .update({ quantity: mergedQty })
            .eq("id", existing.id);
        } else {
          await supabase.from("cart_items").insert({
            cart_id: cartId,
            product_id: item.productId,
            variant_id: item.variantId,
            quantity: mergedQty,
          });
        }
      }
    } else if (payload.action === "clear") {
      await supabase.from("cart_items").delete().eq("cart_id", cartId);
    }

    const couponCode =
      payload.action === "clear" ? null : payload.couponCode ?? null;
    const shippingMethod =
      payload.action === "quote"
        ? payload.shippingMethod ?? "standard"
        : "standard";
    const quote = await fetchUserCartQuote(
      supabase,
      cartId,
      couponCode,
      expectedPriceMap,
      shippingMethod
    );

    return NextResponse.json({
      configured: true,
      authenticated: true,
      quote: {
        ...quote,
        notices: Array.from(new Set([...mergeNotices, ...quote.notices])),
      },
    });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      {
        error: err instanceof Error ? err.message : "Failed to update cart.",
      },
      { status: 500 }
    );
  }
}
