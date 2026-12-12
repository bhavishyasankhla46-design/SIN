import { NextResponse } from "next/server";
import { COD_CONFIG } from "@/lib/config/commerce";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export async function GET(
  _request: Request,
  context: { params: Promise<{ id: string }> }
) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      { configured: false, error: "Supabase is not configured." },
      { status: 503 }
    );
  }

  try {
    const { id } = await context.params;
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

    const { data: order, error } = await supabase
      .from("orders")
      .select(
        "id, order_number, status, payment_status, payment_method, stock_decremented, total_amount, updated_at"
      )
      .eq("id", id)
      .eq("user_id", user.id)
      .maybeSingle();

    if (error) {
      return NextResponse.json({ error: error.message }, { status: 400 });
    }
    if (!order) {
      return NextResponse.json({ error: "Order not found." }, { status: 404 });
    }

    const { data: payments } = await supabase
      .from("payments")
      .select("id, provider, provider_order_id, provider_payment_id, amount, currency, status, method, created_at")
      .eq("order_id", order.id)
      .order("created_at", { ascending: false });

    return NextResponse.json({
      configured: true,
      order: {
        id: order.id,
        orderNumber: order.order_number,
        status: order.status,
        paymentStatus: order.payment_status,
        paymentStatusLabel:
          order.payment_method === "cod"
            ? COD_CONFIG.displayPaymentStatus
            : order.payment_status,
        paymentMethod: order.payment_method,
        stockDecremented: order.stock_decremented,
        totalAmount: Number(order.total_amount),
        updatedAt: order.updated_at,
      },
      payments: payments ?? [],
    });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      { error: "Unable to read order status." },
      { status: 500 }
    );
  }
}
