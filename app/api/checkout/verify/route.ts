import { NextResponse } from "next/server";
import { RazorpayConfigError } from "@/lib/razorpay/env";
import {
  fetchRazorpayPaymentDetails,
  verifyRazorpayCheckoutSignature,
} from "@/lib/razorpay/server";
import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { verifyRazorpayPaymentSchema } from "@/lib/validation/checkout";

/**
 * Server-side Razorpay checkout signature verifier.
 * Stores signature proof (`authorized`) and clears the active bag, but
 * NEVER marks an order `captured` (paid) solely from this callback —
 * `POST /api/webhooks/razorpay` is the authoritative confirmation source.
 */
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

    const ip = await getClientIp();
    const limit = checkRateLimit(`checkout_verify:${user.id}:${ip}`, {
      maxRequests: 15,
      windowMs: 60_000,
    });
    if (!limit.allowed) {
      return NextResponse.json(
        { verified: false, error: formatRetryAfterMessage(limit.retryAfterSeconds) },
        { status: 429 }
      );
    }

    const rawBody = (await request.json()) as unknown;
    const parsed = verifyRazorpayPaymentSchema.safeParse(rawBody);
    if (!parsed.success) {
      return NextResponse.json(
        { verified: false, error: "Invalid payment verification payload." },
        { status: 400 }
      );
    }

    const { orderId, razorpayOrderId, razorpayPaymentId, razorpaySignature } =
      parsed.data;

    const supabaseAdmin = createSupabaseAdminClient();

    const { data: orderRow, error: orderErr } = await supabaseAdmin
      .from("orders")
      .select("id, user_id, order_number, status, payment_status, total_amount, currency")
      .eq("id", orderId)
      .maybeSingle();

    if (orderErr || !orderRow || orderRow.user_id !== user.id) {
      return NextResponse.json(
        { verified: false, error: "Order not found." },
        { status: 404 }
      );
    }

    // Confirm the razorpayOrderId belongs to this order in payments table
    const { data: matchingAttempt } = await supabaseAdmin
      .from("payments")
      .select("id, status, provider_payment_id")
      .eq("order_id", orderId)
      .eq("provider_order_id", razorpayOrderId)
      .order("created_at", { ascending: false })
      .limit(1)
      .maybeSingle();

    if (!matchingAttempt) {
      return NextResponse.json(
        {
          verified: false,
          error: "Razorpay order mismatch against internal order record.",
        },
        { status: 400 }
      );
    }

    const isSignatureValid = verifyRazorpayCheckoutSignature({
      razorpayOrderId,
      razorpayPaymentId,
      razorpaySignature,
    });

    if (!isSignatureValid) {
      await supabaseAdmin.rpc("record_payment_failure_atomic", {
        p_order_id: orderId,
        p_provider_order_id: razorpayOrderId,
        p_provider_payment_id: razorpayPaymentId,
        p_raw_payload: {
          stage: "checkout_signature_verify",
          error: "HMAC signature mismatch",
        },
        p_mark_cancelled: false,
      });

      return NextResponse.json(
        {
          verified: false,
          error: "Payment signature verification failed.",
        },
        { status: 400 }
      );
    }

    const paymentDetails = await fetchRazorpayPaymentDetails(razorpayPaymentId);

    // Update payment row to authorized ONLY if not already captured by webhook
    if (matchingAttempt.status !== "captured") {
      await supabaseAdmin
        .from("payments")
        .update({
          provider_payment_id: razorpayPaymentId,
          provider_signature: razorpaySignature,
          method: paymentDetails?.method ?? null,
          status: "authorized",
          raw_payload: {
            callbackVerified: true,
            paymentDetails,
          },
        })
        .eq("id", matchingAttempt.id);
    }

    // Move order payment_status -> authorized only if still pending (never overwrite captured!)
    if (orderRow.payment_status === "pending") {
      await supabaseAdmin
        .from("orders")
        .update({ payment_status: "authorized" })
        .eq("id", orderId)
        .eq("payment_status", "pending");
    }

    // Clear user's active bag items cleanly now that checkout signature succeeded
    const { data: cartRow } = await supabaseAdmin
      .from("carts")
      .select("id")
      .eq("user_id", user.id)
      .maybeSingle();
    if (cartRow?.id) {
      await supabaseAdmin.from("cart_items").delete().eq("cart_id", cartRow.id);
    }

    const { data: freshOrder } = await supabaseAdmin
      .from("orders")
      .select("id, order_number, status, payment_status")
      .eq("id", orderId)
      .single();

    return NextResponse.json({
      verified: true,
      awaitingWebhook: freshOrder?.payment_status !== "captured",
      orderId: freshOrder?.id ?? orderId,
      orderNumber: freshOrder?.order_number ?? orderRow.order_number,
      orderStatus: freshOrder?.status ?? orderRow.status,
      paymentStatus: freshOrder?.payment_status ?? "authorized",
    });
  } catch (err) {
    if (isSupabaseError(err) || err instanceof RazorpayConfigError) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      { verified: false, error: "Unable to verify payment signature." },
      { status: 500 }
    );
  }
}
