import "server-only";

import { createSupabaseServerClient } from "@/lib/supabase/server";
import type {
  CancelStatus,
  OrderHistoryEntry,
  OrderItemRecord,
  OrderRecord,
  OrderStatus,
  PaymentAttemptRecord,
  ReturnRequestRecord,
} from "@/types";

export async function fetchCustomerOrderRecord(
  orderId: string,
  userId: string
): Promise<OrderRecord | null> {
  const supabase = await createSupabaseServerClient();

  const { data: orderRow, error } = await supabase
    .from("orders")
    .select("*")
    .eq("id", orderId)
    .eq("user_id", userId)
    .maybeSingle();

  if (error || !orderRow) return null;

  const [
    { data: itemRows },
    { data: paymentRows },
    { data: historyRows },
    { data: returnRows },
  ] = await Promise.all([
    supabase
      .from("order_items")
      .select("*")
      .eq("order_id", orderRow.id)
      .order("created_at", { ascending: true }),
    supabase
      .from("payments")
      .select("*")
      .eq("order_id", orderRow.id)
      .order("created_at", { ascending: false }),
    supabase
      .from("order_status_history")
      .select("*")
      .eq("order_id", orderRow.id)
      .order("created_at", { ascending: true }),
    supabase
      .from("returns")
      .select("*")
      .eq("order_id", orderRow.id)
      .eq("user_id", userId)
      .order("created_at", { ascending: false }),
  ]);

  const items: OrderItemRecord[] = (itemRows ?? []).map((row) => ({
    id: row.id,
    productId: row.product_id,
    variantId: row.variant_id,
    productName: row.product_name,
    brand: row.brand,
    sku: row.sku,
    size: row.size,
    color: row.color,
    hsnCode: row.hsn_code,
    taxRatePercent: Number(row.tax_rate_percent),
    taxAmount: Number(row.tax_amount),
    unitPrice: Number(row.unit_price),
    quantity: row.quantity,
    lineTotal: Number(row.line_total),
  }));

  const payments: PaymentAttemptRecord[] = (paymentRows ?? []).map((row) => ({
    id: row.id,
    provider: row.provider,
    providerOrderId: row.provider_order_id,
    providerPaymentId: row.provider_payment_id,
    amount: Number(row.amount),
    currency: row.currency,
    status: row.status,
    method: row.method,
    createdAt: row.created_at,
  }));

  const history: OrderHistoryEntry[] = (historyRows ?? []).map((row) => ({
    id: row.id,
    previousStatus: row.previous_status,
    newStatus: row.new_status,
    actorRole: row.actor_role,
    note: row.note,
    createdAt: row.created_at,
  }));

  const returns: ReturnRequestRecord[] = (returnRows ?? []).map((row) => ({
    id: row.id,
    orderId: row.order_id,
    reason: row.reason,
    status: row.status,
    refundAmount: row.refund_amount !== null ? Number(row.refund_amount) : null,
    adminNote: row.admin_note,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  }));

  return {
    id: orderRow.id,
    orderNumber: orderRow.order_number,
    status: orderRow.status as OrderStatus,
    paymentStatus: orderRow.payment_status,
    paymentMethod: orderRow.payment_method,
    shippingMethod: orderRow.shipping_method,
    customerName: orderRow.customer_name ?? "",
    customerEmail: orderRow.customer_email ?? "",
    customerPhone: orderRow.customer_phone ?? "",
    currency: "INR",
    subtotalAmount: Number(orderRow.subtotal_amount),
    discountAmount: Number(orderRow.discount_amount),
    shippingAmount: Number(orderRow.shipping_amount),
    taxRatePercent: Number(orderRow.tax_rate_percent),
    taxAmount: Number(orderRow.tax_amount),
    cgstAmount: Number(orderRow.cgst_amount),
    sgstAmount: Number(orderRow.sgst_amount),
    igstAmount: Number(orderRow.igst_amount),
    totalAmount: Number(orderRow.total_amount),
    customerGstin: orderRow.customer_gstin,
    couponCode: orderRow.coupon_code,
    stockDecremented: Boolean(orderRow.stock_decremented),
    trackingNumber: orderRow.tracking_number,
    trackingCarrier: orderRow.tracking_carrier,
    deliveredAt: orderRow.delivered_at,
    cancelStatus: (orderRow.cancel_status ?? "none") as CancelStatus,
    cancelReason: orderRow.cancel_reason,
    cancelAdminNote: orderRow.cancel_admin_note,
    shippingAddress: (orderRow.shipping_address ?? {}) as Record<
      string,
      string | undefined
    >,
    billingAddress: (orderRow.billing_address ?? {}) as Record<
      string,
      string | undefined
    >,
    notes: orderRow.notes,
    createdAt: orderRow.created_at,
    items,
    payments,
    history,
    returns,
  };
}
