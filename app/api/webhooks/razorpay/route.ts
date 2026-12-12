import crypto from "node:crypto";
import { NextResponse } from "next/server";
import { sendOrderConfirmationEmailHook } from "@/lib/notifications/orderConfirmation";
import { RazorpayConfigError } from "@/lib/razorpay/env";
import { verifyRazorpayWebhookSignature } from "@/lib/razorpay/server";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";

interface RazorpayWebhookPayload {
  event: string;
  created_at?: number;
  payload?: {
    payment?: {
      entity?: {
        id: string;
        order_id?: string;
        amount?: number;
        currency?: string;
        status?: string;
        method?: string;
        notes?: Record<string, string>;
      };
    };
    refund?: {
      entity?: {
        id: string;
        payment_id?: string;
        amount?: number;
        status?: string;
      };
    };
  };
}

/**
 * Authoritative Razorpay Webhook Handler.
 * - Verifies `x-razorpay-signature` against the exact raw request body.
 * - Enforces idempotency via `public.webhook_events`.
 * - Atomically confirms orders + decrements stock on `payment.captured`.
 * - Records failures and restores stock atomically on `payment.failed` and refund events.
 */
export async function POST(request: Request) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      { configured: false, error: "Supabase is not configured." },
      { status: 503 }
    );
  }

  let rawBody = "";
  try {
    rawBody = await request.text();
  } catch {
    return NextResponse.json(
      { error: "Unable to read raw request body." },
      { status: 400 }
    );
  }

  const headerSignature = request.headers.get("x-razorpay-signature") ?? "";
  if (!headerSignature) {
    return NextResponse.json(
      { error: "Missing x-razorpay-signature header." },
      { status: 401 }
    );
  }

  try {
    const valid = verifyRazorpayWebhookSignature(rawBody, headerSignature);
    if (!valid) {
      return NextResponse.json(
        { error: "Invalid webhook signature." },
        { status: 401 }
      );
    }
  } catch (err) {
    if (err instanceof RazorpayConfigError) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      { error: "Webhook signature verification failed." },
      { status: 401 }
    );
  }

  let eventData: RazorpayWebhookPayload;
  try {
    eventData = JSON.parse(rawBody) as RazorpayWebhookPayload;
  } catch {
    return NextResponse.json({ error: "Invalid JSON payload." }, { status: 400 });
  }

  const eventType = eventData.event ?? "unknown";
  const paymentEntity = eventData.payload?.payment?.entity;
  const refundEntity = eventData.payload?.refund?.entity;

  const headerEventId = request.headers.get("x-razorpay-event-id")?.trim();
  const fallbackKeySource = JSON.stringify({
    eventType,
    paymentId: paymentEntity?.id ?? null,
    refundId: refundEntity?.id ?? null,
    status: paymentEntity?.status ?? refundEntity?.status ?? null,
    createdAt: eventData.created_at ?? null,
  });
  const eventKey =
    headerEventId ||
    crypto.createHash("sha256").update(fallbackKeySource).digest("hex");

  try {
    const supabaseAdmin = createSupabaseAdminClient();

    // Idempotency guard: ignore duplicate event deliveries
    const { data: existingEvent } = await supabaseAdmin
      .from("webhook_events")
      .select("event_key")
      .eq("event_key", eventKey)
      .maybeSingle();

    if (existingEvent) {
      return NextResponse.json({ ok: true, duplicate: true, eventKey });
    }

    const providerOrderId = paymentEntity?.order_id ?? null;
    const providerPaymentId =
      paymentEntity?.id ?? refundEntity?.payment_id ?? null;

    // Resolve internal order_id cleanly via payments lookup or Razorpay order notes
    let resolvedOrderId: string | null =
      paymentEntity?.notes?.orderId ?? null;

    if (!resolvedOrderId && providerOrderId) {
      const { data: paymentRow } = await supabaseAdmin
        .from("payments")
        .select("order_id")
        .eq("provider_order_id", providerOrderId)
        .limit(1)
        .maybeSingle();
      resolvedOrderId = paymentRow?.order_id ?? null;
    }

    if (!resolvedOrderId && providerPaymentId) {
      const { data: paymentRow } = await supabaseAdmin
        .from("payments")
        .select("order_id")
        .eq("provider_payment_id", providerPaymentId)
        .limit(1)
        .maybeSingle();
      resolvedOrderId = paymentRow?.order_id ?? null;
    }

    if (eventType === "payment.captured" && resolvedOrderId && providerPaymentId) {
      const { data: confirmedOrder, error: confirmErr } =
        await supabaseAdmin.rpc("confirm_order_payment_atomic", {
          p_order_id: resolvedOrderId,
          p_provider_order_id: providerOrderId,
          p_provider_payment_id: providerPaymentId,
          p_provider_signature: headerSignature,
          p_method: paymentEntity?.method ?? null,
          p_raw_payload: eventData,
        });

      if (confirmErr) {
        return NextResponse.json(
          { error: confirmErr.message },
          { status: 409 }
        );
      }

      const orderRecord = confirmedOrder as {
        id: string;
        user_id: string;
        order_number: string;
        customer_email: string | null;
        customer_name: string | null;
        total_amount: number | string;
        confirmation_email_sent_at: string | null;
      } | null;

      // Ensure customer's cart is cleared cleanly upon confirmed payment
      if (orderRecord?.user_id) {
        const { data: cartRow } = await supabaseAdmin
          .from("carts")
          .select("id")
          .eq("user_id", orderRecord.user_id)
          .maybeSingle();
        if (cartRow?.id) {
          await supabaseAdmin
            .from("cart_items")
            .delete()
            .eq("cart_id", cartRow.id);
        }
      }

      if (orderRecord && !orderRecord.confirmation_email_sent_at) {
        await sendOrderConfirmationEmailHook({
          orderId: orderRecord.id,
          orderNumber: orderRecord.order_number,
          recipientEmail: orderRecord.customer_email ?? "",
          recipientName: orderRecord.customer_name ?? "Customer",
          totalAmount: Number(orderRecord.total_amount),
          paymentMethod: "razorpay",
        });
      }
    } else if (eventType === "payment.failed" && resolvedOrderId) {
      const { error: failErr } = await supabaseAdmin.rpc(
        "record_payment_failure_atomic",
        {
          p_order_id: resolvedOrderId,
          p_provider_order_id: providerOrderId,
          p_provider_payment_id: providerPaymentId,
          p_method: paymentEntity?.method ?? null,
          p_raw_payload: eventData,
          p_mark_cancelled: false,
        }
      );

      if (failErr) {
        return NextResponse.json({ error: failErr.message }, { status: 409 });
      }
    } else if (
      (eventType === "refund.created" || eventType === "refund.processed") &&
      resolvedOrderId
    ) {
      const { error: refundErr } = await supabaseAdmin.rpc(
        "record_order_refund_atomic",
        {
          p_order_id: resolvedOrderId,
          p_provider_payment_id: providerPaymentId,
          p_raw_payload: eventData,
        }
      );

      if (refundErr) {
        return NextResponse.json(
          { error: refundErr.message },
          { status: 409 }
        );
      }
    }

    // Record idempotency entry after handling succeeds
    await supabaseAdmin.from("webhook_events").insert({
      event_key: eventKey,
      event_type: eventType,
      provider_order_id: providerOrderId,
      provider_payment_id: providerPaymentId,
      order_id: resolvedOrderId,
      payload: eventData,
    });

    return NextResponse.json({
      ok: true,
      eventKey,
      eventType,
      orderId: resolvedOrderId,
    });
  } catch (err) {
    if (isSupabaseError(err)) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      { error: "Failed to process Razorpay webhook." },
      { status: 500 }
    );
  }
}
