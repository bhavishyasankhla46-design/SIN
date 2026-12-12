import { NextResponse } from "next/server";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import type { UserAddress } from "@/types";

export async function GET() {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      { configured: false, authenticated: false, profile: null, addresses: [] },
      { status: 503 }
    );
  }

  try {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();

    if (!user) {
      return NextResponse.json({
        configured: true,
        authenticated: false,
        profile: null,
        addresses: [],
      });
    }

    const [{ data: profile }, { data: addressRows }] = await Promise.all([
      supabase
        .from("profiles")
        .select("full_name, email, phone")
        .eq("id", user.id)
        .maybeSingle(),
      supabase
        .from("addresses")
        .select("*")
        .eq("user_id", user.id)
        .order("is_default", { ascending: false })
        .order("created_at", { ascending: false }),
    ]);

    const addresses: UserAddress[] = (addressRows ?? []).map((row) => ({
      id: row.id,
      userId: row.user_id,
      label: row.label,
      fullName: row.full_name,
      phone: row.phone,
      line1: row.line1,
      line2: row.line2 ?? "",
      landmark: row.landmark ?? "",
      city: row.city,
      state: row.state,
      postalCode: row.postal_code,
      countryCode: row.country_code,
      gstin: row.gstin ?? "",
      isDefault: row.is_default,
    }));

    return NextResponse.json({
      configured: true,
      authenticated: true,
      profile: {
        fullName:
          profile?.full_name ||
          (user.user_metadata?.full_name as string | undefined) ||
          "",
        email: profile?.email || user.email || "",
        phone: profile?.phone || "",
      },
      addresses,
    });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      { error: "Unable to load checkout account context." },
      { status: 500 }
    );
  }
}
