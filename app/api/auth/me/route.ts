import { NextResponse } from "next/server";
import { isSupabaseConfigured } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export async function GET() {
  if (!isSupabaseConfigured()) {
    return NextResponse.json({ configured: false, user: null });
  }

  try {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();

    if (!user) {
      return NextResponse.json({ configured: true, user: null });
    }

    const { data: profile } = await supabase
      .from("profiles")
      .select("full_name, role")
      .eq("id", user.id)
      .maybeSingle();

    return NextResponse.json({
      configured: true,
      user: {
        id: user.id,
        email: user.email ?? "",
        fullName:
          profile?.full_name ||
          (user.user_metadata?.full_name as string | undefined) ||
          "",
        role: profile?.role ?? "customer",
      },
    });
  } catch {
    return NextResponse.json({ configured: true, user: null });
  }
}
