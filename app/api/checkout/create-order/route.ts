import { NextResponse } from "next/server";
import { COD_CONFIG } from "@/lib/config/commerce";
import { sendOrderConfirmationEmailHook } from "@/lib/notifications/orderConfirmation";
import {
  getCheckoutConfigSnapshot,
  RazorpayConfigError,
} from "@/lib/razorpay/env";
import { createRazorpayTestOrder } from "@/lib/razorpay/server";
import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { createCheckoutOrderSchema } from "@/lib/validation/checkout";

export async function POST(request: Request) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      {
        configured: false,
        error:
          "Supabase is not configured. Add NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY, and SUPABASE_SERVICE_ROLE_KEY to .env.local.",
      },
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
        {
          error:
            "Please sign in or create a VELZORA account to place an order. Your guest bag items sync automatically.",
        },
        { status: 401 }
      );
    }

    const clientIp = await getClientIp();
    const rate = checkRateLimit(`checkout_create:${user.id}:${clientIp}`, {
      maxRequests: 12,
      windowMs: 60_000,
    });
    if (!rate.allowed) {
      return NextResponse.json(
        {
          error: formatRetryAfterMessage(rate.retryAfterSeconds),
        },
        { status: 429 }
      );
    }

    const rawBody = (await request.json()) as unknown;
    const parsed = createCheckoutOrderSchema.safeParse(rawBody);
    if (!parsed.success) {
      return NextResponse.json(
        {
          error:
            parsed.error.issues[0]?.message ??
            "Please fix invalid checkout fields before continuing.",
        },
        { status: 400 }
      );
    }

    const input = parsed.data;
    const configSnapshot = getCheckoutConfigSnapshot();

    if (input.paymentMethod === "cod" && !configSnapshot.codEnabled) {
      return NextResponse.json(
        { error: "Cash on Delivery is currently disabled." },
        { status: 400 }
      );
    }

    if (input.paymentMethod === "razorpay") {
      if (configSnapshot.liveKeyBlocked) {
        return NextResponse.json(
          {
            configured: false,
            error:
              "Live Razorpay keys (rzp_live_*) are blocked. Use Test Mode keys (rzp_test_*) only.",
          },
          { status: 503 }
        );
      }
      if (!configSnapshot.razorpayConfigured) {
        return NextResponse.json(
          {
            configured: false,
            error: `Payments are not configured. Set ${configSnapshot.missingRazorpayVars.join(", ")} in .env.local.`,
            missingVars: configSnapshot.missingRazorpayVars,
          },
          { status: 503 }
        );
      }
    }

    // Fetch authoritative customer cart items stored in Postgres
    const { data: cartRow, error: cartErr } = await supabase
      .from("carts")
      .select("id")
      .eq("user_id", user.id)
      .maybeSingle();

    if (cartErr || !cartRow) {
      return NextResponse.json(
        { error: "Your shopping bag is empty." },
        { status: 400 }
      );
    }

    const { data: cartItems, error: itemsErr } = await supabase
      .from("cart_items")
      .select("variant_id, quantity")
      .eq("cart_id", cartRow.id);

    if (itemsErr || !cartItems || cartItems.length === 0) {
      return NextResponse.json(
        { error: "Your shopping bag is empty." },
        { status: 400 }
      );
    }

    const supabaseAdmin = createSupabaseAdminClient();

    const shippingAddressJson = {
      fullName: input.shippingAddress.fullName,
      phone: input.shippingAddress.phone,
      line1: input.shippingAddress.line1,
      line2: input.shippingAddress.line2 || "",
      landmark: input.shippingAddress.landmark || "",
      city: input.shippingAddress.city,
      state: input.shippingAddress.state,
      postalCode: input.shippingAddress.postalCode,
      countryCode: "IN",
      gstin: input.shippingAddress.gstin || "",
    };

    const billingAddressJson =
      input.billingSameAsShipping || !input.billingAddress
        ? shippingAddressJson
        : {
            fullName: input.billingAddress.fullName,
            phone: input.billingAddress.phone,
            line1: input.billingAddress.line1,
            line2: input.billingAddress.line2 || "",
            landmark: input.billingAddress.landmark || "",
            city: input.billingAddress.city,
            state: input.billingAddress.state,
            postalCode: input.billingAddress.postalCode,
            countryCode: "IN",
            gstin: input.billingAddress.gstin || "",
          };

    // Create order & recalculate totals exclusively from Postgres catalog/coupons
    const { data: orderData, error: rpcError } = await supabaseAdmin.rpc(
      "create_checkout_order_atomic",
      {
        p_user_id: user.id,
        p_items: cartItems.map((item) => ({
          variant_id: item.variant_id,
          quantity: item.quantity,
        })),
        p_shipping_address: shippingAddressJson,
        p_billing_address: billingAddressJson,
        p_customer_name: input.customer.fullName,
        p_customer_email: input.customer.email,
        p_customer_phone: input.customer.phone,
        p_customer_gstin: input.shippingAddress.gstin || null,
        p_coupon_code: input.couponCode?.trim() || null,
        p_shipping_method: input.shippingMethod,
        p_payment_method: input.paymentMethod,
        p_cod_initial_status: configSnapshot.codInitialStatus,
        p_cod_max_amount: configSnapshot.codMaxOrderValue,
        p_currency: "INR",
        p_locale: "en-IN",
        p_notes: input.notes || null,
      }
    );

    if (rpcError || !orderData) {
      return NextResponse.json(
        {
          error:
            rpcError?.message ??
            "Could not create order. Please review bag availability.",
        },
        { status: 400 }
      );
    }

    const order = orderData as {
      id: string;
      order_number: string;
      status: string;
      payment_status: string;
      total_amount: number | string;
      currency: string;
    };

    // Optionally save shipping address for convenience under user's own RLS
    if (input.saveAddress) {
      await supabase.from("addresses").insert({
        user_id: user.id,
        label: "Checkout",
        full_name: input.shippingAddress.fullName,
        phone: input.shippingAddress.phone,
        line1: input.shippingAddress.line1,
        line2: input.shippingAddress.line2 || null,
        landmark: input.shippingAddress.landmark || null,
        city: input.shippingAddress.city,
        state: input.shippingAddress.state,
        postal_code: input.shippingAddress.postalCode,
        country_code: "IN",
        gstin: input.shippingAddress.gstin || null,
        is_default: false,
      });
    }

    const totalAmount = Number(order.total_amount);

    // Cash on Delivery branch: clear cart and return confirmed/pending order
    if (input.paymentMethod === "cod") {
      await supabaseAdmin.from("cart_items").delete().eq("cart_id", cartRow.id);

      await sendOrderConfirmationEmailHook({
        orderId: order.id,
        orderNumber: order.order_number,
        recipientEmail: input.customer.email,
        recipientName: input.customer.fullName,
        totalAmount,
        paymentMethod: "cod",
      });

      return NextResponse.json({
        ok: true,
        paymentMethod: "cod",
        order: {
          id: order.id,
          orderNumber: order.order_number,
          status: order.status,
          paymentStatusLabel: COD_CONFIG.displayPaymentStatus,
          totalAmount,
          currency: order.currency,
        },
      });
    }

    // Razorpay Test Mode order creation using server-recalculated total_amount
    const amountPaise = Math.round(totalAmount * 100);
    let rzpOrder;
    try {
      rzpOrder = await createRazorpayTestOrder({
        amountPaise,
        receipt: order.order_number,
        notes: {
          orderId: order.id,
          orderNumber: order.order_number,
          userId: user.id,
          shippingMethod: input.shippingMethod,
        },
      });
    } catch (rzpErr) {
      await supabaseAdmin.rpc("record_payment_failure_atomic", {
        p_order_id: order.id,
        p_raw_payload: {
          stage: "razorpay_order_create",
          message:
            rzpErr instanceof Error
              ? rzpErr.message
              : "Razorpay order creation failed",
        },
        p_mark_cancelled: true,
      });

      return NextResponse.json(
        {
          error:
            rzpErr instanceof Error
              ? rzpErr.message
              : "Failed to initialize Razorpay test order.",
        },
        { status: 502 }
      );
    }

    // Record initial Razorpay order attempt in public.payments
    await supabaseAdmin.from("payments").insert({
      order_id: order.id,
      user_id: user.id,
      provider: "razorpay",
      provider_order_id: rzpOrder.id,
      amount: totalAmount,
      currency: "INR",
      status: "pending",
      method: input.instrumentHint ?? null,
      raw_payload: rzpOrder,
    });

    return NextResponse.json({
      ok: true,
      paymentMethod: "razorpay",
      order: {
        id: order.id,
        orderNumber: order.order_number,
        totalAmount,
        currency: order.currency,
      },
      razorpay: {
        keyId: configSnapshot.razorpayKeyId,
        orderId: rzpOrder.id,
        amountPaise: rzpOrder.amount,
        currency: rzpOrder.currency,
        customer: input.customer,
      },
    });
  } catch (err) {
    if (isSupabaseError(err) || err instanceof RazorpayConfigError) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }

    return NextResponse.json(
      {
        error:
          err instanceof Error
            ? err.message
            : "Unable to initialize checkout order.",
      },
      { status: 500 }
    );
  }
}
