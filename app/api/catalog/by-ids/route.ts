import { NextResponse } from "next/server";
import { getAllProducts } from "@/lib/repositories";
import { isSupabaseError } from "@/lib/supabase";

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const rawIds = searchParams.get("ids") ?? "";
  const ids = rawIds
    .split(",")
    .map((id) => id.trim())
    .filter(Boolean);

  if (ids.length === 0) {
    return NextResponse.json({ configured: true, products: [] });
  }

  try {
    const allProducts = await getAllProducts();
    const byId = new Map(allProducts.map((p) => [p.id, p]));
    const ordered = ids
      .map((id) => byId.get(id))
      .filter((p): p is NonNullable<typeof p> => Boolean(p));

    return NextResponse.json({ configured: true, products: ordered });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        {
          configured: false,
          error: err.message,
          missingVars: err.missingVars,
          products: [],
        },
        { status: 503 }
      );
    }

    return NextResponse.json(
      {
        configured: false,
        error: "Failed to fetch products.",
        products: [],
      },
      { status: 500 }
    );
  }
}
