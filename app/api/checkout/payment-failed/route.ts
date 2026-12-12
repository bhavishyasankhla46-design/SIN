import { NextResponse } from "next/server";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { recordPaymentFailureSchema } from "@/lib/validation/checkout";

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
    const parsed = recordPaymentFailureSchema.safeParse(body);
    if (!parsed.success) {
      return NextResponse.json(
        { error: "Invalid payment failure payload." },
        { status: 400 }
      );
    }

    const supabaseAdmin = createSupabaseAdminClient();
    const { data: orderRow } = await supabaseAdmin
      .from("orders")
      .select("id, user_id")
      .eq("id", parsed.data.orderId)
      .maybeSingle();

    if (!orderRow || orderRow.user_id !== user.id) {
      return NextResponse.json({ error: "Order not found." }, { status: 404 });
    }

    const { data: updated, error } = await supabaseAdmin.rpc(
      "record_payment_failure_atomic",
      {
        p_order_id: parsed.data.orderId,
        p_provider_order_id: parsed.data.razorpayOrderId ?? null,
        p_provider_payment_id: parsed.data.razorpayPaymentId ?? null,
        p_raw_payload: {
          stage: "client_modal_failure_or_dismiss",
          reason: parsed.data.reason ?? "Payment dismissed or failed in modal",
        },
        p_mark_cancelled: parsed.data.markCancelled,
      }
    );

    if (error) {
      return NextResponse.json({ error: error.message }, { status: 400 });
    }

    return NextResponse.json({
      ok: true,
      order: updated,
    });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      { error: "Unable to record failed payment attempt." },
      { status: 500 }
    );
  }
}
