import { NextResponse } from "next/server";
import { z } from "zod";
import { getAllProducts } from "@/lib/repositories";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const wishlistActionSchema = z.discriminatedUnion("action", [
  z.object({
    action: z.literal("toggle"),
    productId: z.string().uuid(),
  }),
  z.object({
    action: z.literal("remove"),
    productId: z.string().uuid(),
  }),
  z.object({
    action: z.literal("merge"),
    productIds: z.array(z.string().uuid()).max(100),
  }),
  z.object({
    action: z.literal("moveToCart"),
    productId: z.string().uuid(),
    variantId: z.string().uuid().optional(),
  }),
]);

async function getOrCreateWishlistId(
  supabase: Awaited<ReturnType<typeof createSupabaseServerClient>>,
  userId: string
): Promise<string> {
  const { data: existing } = await supabase
    .from("wishlists")
    .select("id")
    .eq("user_id", userId)
    .maybeSingle();

  if (existing?.id) return existing.id;

  const { data: created, error } = await supabase
    .from("wishlists")
    .insert({ user_id: userId })
    .select("id")
    .single();

  if (error || !created) {
    throw new Error(error?.message ?? "Failed to create wishlist.");
  }

  return created.id;
}

async function fetchWishlistPayload(
  supabase: Awaited<ReturnType<typeof createSupabaseServerClient>>,
  wishlistId: string
) {
  const [{ data: itemRows, error }, allProducts] = await Promise.all([
    supabase
      .from("wishlist_items")
      .select("product_id")
      .eq("wishlist_id", wishlistId)
      .order("created_at", { ascending: false }),
    getAllProducts(),
  ]);

  if (error) {
    throw new Error(`Failed to load wishlist items: ${error.message}`);
  }

  const productIds = (itemRows ?? []).map((r) => r.product_id);
  const byId = new Map(allProducts.map((p) => [p.id, p]));
  const products = productIds
    .map((id) => byId.get(id))
    .filter((p): p is NonNullable<typeof p> => Boolean(p));

  return { productIds, products };
}

export async function GET() {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      { configured: false, authenticated: false },
      { status: 503 }
    );
  }

  try {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();

    if (!user) {
      return NextResponse.json({ configured: true, authenticated: false });
    }

    const wishlistId = await getOrCreateWishlistId(supabase, user.id);
    const { productIds, products } = await fetchWishlistPayload(
      supabase,
      wishlistId
    );

    return NextResponse.json({
      configured: true,
      authenticated: true,
      productIds,
      products,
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
          err instanceof Error ? err.message : "Failed to load wishlist.",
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
        { error: "Authentication required." },
        { status: 401 }
      );
    }

    const body = (await request.json()) as unknown;
    const parsed = wishlistActionSchema.safeParse(body);
    if (!parsed.success) {
      return NextResponse.json(
        { error: "Invalid wishlist request." },
        { status: 400 }
      );
    }

    const wishlistId = await getOrCreateWishlistId(supabase, user.id);
    const payload = parsed.data;
    let saved = false;

    if (payload.action === "toggle") {
      const { data: existing } = await supabase
        .from("wishlist_items")
        .select("id")
        .eq("wishlist_id", wishlistId)
        .eq("product_id", payload.productId)
        .maybeSingle();

      if (existing) {
        await supabase.from("wishlist_items").delete().eq("id", existing.id);
        saved = false;
      } else {
        await supabase.from("wishlist_items").insert({
          wishlist_id: wishlistId,
          product_id: payload.productId,
        });
        saved = true;
      }
    } else if (payload.action === "remove") {
      await supabase
        .from("wishlist_items")
        .delete()
        .eq("wishlist_id", wishlistId)
        .eq("product_id", payload.productId);
    } else if (payload.action === "merge") {
      if (payload.productIds.length > 0) {
        const rows = payload.productIds.map((productId) => ({
          wishlist_id: wishlistId,
          product_id: productId,
        }));
        await supabase
          .from("wishlist_items")
          .upsert(rows, { onConflict: "wishlist_id,product_id", ignoreDuplicates: true });
      }
    } else if (payload.action === "moveToCart") {
      // Remove from wishlist and add default/first in-stock variant to customer cart
      const { data: variants } = await supabase
        .from("product_variants")
        .select("id, is_active, inventory(quantity)")
        .eq("product_id", payload.productId)
        .eq("is_active", true);

      const chosen = (variants ?? []).find((v) => {
        if (payload.variantId && v.id !== payload.variantId) return false;
        const inv = Array.isArray(v.inventory) ? v.inventory[0] : v.inventory;
        return (inv?.quantity ?? 0) > 0;
      });

      if (!chosen) {
        return NextResponse.json(
          { error: "Product is currently out of stock." },
          { status: 409 }
        );
      }

      const { data: cartRow } = await supabase
        .from("carts")
        .select("id")
        .eq("user_id", user.id)
        .maybeSingle();

      let cartId = cartRow?.id;
      if (!cartId) {
        const { data: createdCart } = await supabase
          .from("carts")
          .insert({ user_id: user.id, currency: "INR", locale: "en-IN" })
          .select("id")
          .single();
        cartId = createdCart?.id;
      }

      if (cartId) {
        const { data: existingCartItem } = await supabase
          .from("cart_items")
          .select("id, quantity")
          .eq("cart_id", cartId)
          .eq("variant_id", chosen.id)
          .maybeSingle();

        if (existingCartItem) {
          await supabase
            .from("cart_items")
            .update({ quantity: Math.min(10, existingCartItem.quantity + 1) })
            .eq("id", existingCartItem.id);
        } else {
          await supabase.from("cart_items").insert({
            cart_id: cartId,
            product_id: payload.productId,
            variant_id: chosen.id,
            quantity: 1,
          });
        }
      }

      await supabase
        .from("wishlist_items")
        .delete()
        .eq("wishlist_id", wishlistId)
        .eq("product_id", payload.productId);
    }

    const { productIds, products } = await fetchWishlistPayload(
      supabase,
      wishlistId
    );

    return NextResponse.json({
      configured: true,
      authenticated: true,
      saved,
      productIds,
      products,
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
          err instanceof Error ? err.message : "Failed to update wishlist.",
      },
      { status: 500 }
    );
  }
}
