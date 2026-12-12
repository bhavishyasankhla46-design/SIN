"use server";

import { revalidatePath } from "next/cache";
import {
  canRequestCancellation,
  canRequestReturn,
} from "@/lib/orders/lifecycle";
import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { isSupabaseConfigured, isSupabaseError } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { zodToFieldErrors } from "@/lib/validation/auth";
import {
  cancellationRequestSchema,
  returnRequestSchema,
} from "@/lib/validation/orders";
import type { FormActionState, OrderStatus, ReturnRequestRecord } from "@/types";

export async function requestOrderCancellationAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return { status: "error", message: "Supabase is not configured." };
  }

  const parsed = cancellationRequestSchema.safeParse({
    orderId: String(formData.get("orderId") ?? ""),
    reason: String(formData.get("reason") ?? ""),
  });

  if (!parsed.success) {
    return {
      status: "error",
      message: "Please provide a valid cancellation reason.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  try {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();

    if (!user) {
      return { status: "error", message: "Please sign in to manage orders." };
    }

    const clientIp = await getClientIp();
    const limit = checkRateLimit(`order_cancel:${user.id}:${clientIp}`, {
      maxRequests: 8,
      windowMs: 10 * 60 * 1000,
    });
    if (!limit.allowed) {
      return {
        status: "error",
        message: formatRetryAfterMessage(limit.retryAfterSeconds),
      };
    }

    const { data: order, error } = await supabase
      .from("orders")
      .select("id, user_id, status, cancel_status")
      .eq("id", parsed.data.orderId)
      .eq("user_id", user.id)
      .maybeSingle();

    if (error || !order) {
      return { status: "error", message: "Order not found." };
    }

    if (
      !canRequestCancellation(
        order.status as OrderStatus,
        (order.cancel_status ?? "none") as "none" | "requested" | "approved" | "rejected"
      )
    ) {
      return {
        status: "error",
        message:
          "This order is no longer eligible for cancellation or already has a pending request.",
      };
    }

    const supabaseAdmin = createSupabaseAdminClient();
    const { error: updateErr } = await supabaseAdmin
      .from("orders")
      .update({
        cancel_status: "requested",
        cancel_reason: parsed.data.reason,
        cancel_requested_at: new Date().toISOString(),
      })
      .eq("id", order.id)
      .eq("user_id", user.id);

    if (updateErr) {
      return { status: "error", message: updateErr.message };
    }

    await supabaseAdmin.from("order_status_history").insert({
      order_id: order.id,
      previous_status: order.status,
      new_status: order.status,
      changed_by: user.id,
      actor_role: "customer",
      note: `Cancellation requested: ${parsed.data.reason}`,
    });

    revalidatePath("/orders");
    revalidatePath(`/orders/${order.id}`);
    revalidatePath(`/orders/${order.id}/tracking`);

    return {
      status: "success",
      message:
        "Cancellation request submitted. An administrator will review and process your refund/stock release.",
    };
  } catch (err) {
    if (isSupabaseError(err)) {
      return { status: "error", message: err.message };
    }
    return {
      status: "error",
      message: "Unable to submit cancellation request.",
    };
  }
}

export async function requestOrderReturnAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return { status: "error", message: "Supabase is not configured." };
  }

  const parsed = returnRequestSchema.safeParse({
    orderId: String(formData.get("orderId") ?? ""),
    reason: String(formData.get("reason") ?? ""),
  });

  if (!parsed.success) {
    return {
      status: "error",
      message: "Please provide a valid return reason.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  try {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();

    if (!user) {
      return { status: "error", message: "Please sign in to request returns." };
    }

    const clientIp = await getClientIp();
    const limit = checkRateLimit(`order_return:${user.id}:${clientIp}`, {
      maxRequests: 8,
      windowMs: 10 * 60 * 1000,
    });
    if (!limit.allowed) {
      return {
        status: "error",
        message: formatRetryAfterMessage(limit.retryAfterSeconds),
      };
    }

    const [{ data: order }, { data: returnRows }] = await Promise.all([
      supabase
        .from("orders")
        .select("id, user_id, status, delivered_at, total_amount")
        .eq("id", parsed.data.orderId)
        .eq("user_id", user.id)
        .maybeSingle(),
      supabase
        .from("returns")
        .select("id, order_id, reason, status, refund_amount, admin_note, created_at, updated_at")
        .eq("order_id", parsed.data.orderId)
        .eq("user_id", user.id),
    ]);

    if (!order) {
      return { status: "error", message: "Order not found." };
    }

    const existingReturns: ReturnRequestRecord[] = (returnRows ?? []).map((r) => ({
      id: r.id,
      orderId: r.order_id,
      reason: r.reason,
      status: r.status,
      refundAmount: r.refund_amount !== null ? Number(r.refund_amount) : null,
      adminNote: r.admin_note,
      createdAt: r.created_at,
      updatedAt: r.updated_at,
    }));

    const eligibility = canRequestReturn(
      order.status as OrderStatus,
      order.delivered_at,
      existingReturns
    );

    if (!eligibility.allowed) {
      return {
        status: "error",
        message: eligibility.reason ?? "This order is not eligible for return.",
      };
    }

    // Customer insert enforced by RLS ("Customers request returns on own orders")
    const { error: insertErr } = await supabase.from("returns").insert({
      order_id: order.id,
      user_id: user.id,
      reason: parsed.data.reason,
      status: "requested",
      refund_amount: Number(order.total_amount),
      currency: "INR",
    });

    if (insertErr) {
      return { status: "error", message: insertErr.message };
    }

    const supabaseAdmin = createSupabaseAdminClient();
    await supabaseAdmin.from("order_status_history").insert({
      order_id: order.id,
      previous_status: order.status,
      new_status: order.status,
      changed_by: user.id,
      actor_role: "customer",
      note: `Return requested within return window: ${parsed.data.reason}`,
    });

    revalidatePath("/orders");
    revalidatePath(`/orders/${order.id}`);

    return {
      status: "success",
      message:
        "Return request submitted. Pickup & refund progress will update on this page.",
    };
  } catch (err) {
    if (isSupabaseError(err)) {
      return { status: "error", message: err.message };
    }
    return {
      status: "error",
      message: "Unable to submit return request.",
    };
  }
}
