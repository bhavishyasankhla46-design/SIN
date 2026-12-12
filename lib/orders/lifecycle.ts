import { ORDER_POLICY_CONFIG } from "@/lib/config/commerce";
import type { CancelStatus, OrderStatus, ReturnRequestRecord } from "@/types";

export interface TimelineStageMeta {
  key: OrderStatus;
  label: string;
  description: string;
}

export const ORDER_FORWARD_TIMELINE: TimelineStageMeta[] = [
  {
    key: "pending_payment",
    label: "Pending",
    description: "Order initialized and awaiting verification or confirmation.",
  },
  {
    key: "confirmed",
    label: "Confirmed",
    description: "Order accepted and inventory reserved.",
  },
  {
    key: "processing",
    label: "Processing",
    description: "Items picked, quality-checked, and packed at fulfillment.",
  },
  {
    key: "shipped",
    label: "Shipped",
    description: "Dispatched from VELZORA fulfillment hub.",
  },
  {
    key: "out_for_delivery",
    label: "Out for Delivery",
    description: "Courier partner is en route to your address.",
  },
  {
    key: "delivered",
    label: "Delivered",
    description: "Delivered to recipient.",
  },
];

export const ORDER_TERMINAL_OUTCOMES: Record<
  "cancelled" | "returned" | "refunded",
  TimelineStageMeta
> = {
  cancelled: {
    key: "cancelled",
    label: "Cancelled",
    description: "Order cancelled and reserved stock restored.",
  },
  returned: {
    key: "returned",
    label: "Returned",
    description: "Delivered items returned under return window policy.",
  },
  refunded: {
    key: "refunded",
    label: "Refunded",
    description: "Refund processed back to original payment method.",
  },
};

export const ALL_ORDER_STATUSES: { value: OrderStatus; label: string }[] = [
  { value: "pending_payment", label: "Pending" },
  { value: "confirmed", label: "Confirmed" },
  { value: "processing", label: "Processing" },
  { value: "shipped", label: "Shipped" },
  { value: "out_for_delivery", label: "Out for Delivery" },
  { value: "delivered", label: "Delivered" },
  { value: "cancelled", label: "Cancelled" },
  { value: "returned", label: "Returned" },
  { value: "refunded", label: "Refunded" },
];

export function formatOrderStatusLabel(status: OrderStatus): string {
  return (
    ALL_ORDER_STATUSES.find((item) => item.value === status)?.label ??
    status.replace(/_/g, " ")
  );
}

export function canRequestCancellation(
  status: OrderStatus,
  cancelStatus: CancelStatus = "none"
): boolean {
  if (cancelStatus !== "none") return false;
  return (
    ORDER_POLICY_CONFIG.cancellableStatuses as readonly string[]
  ).includes(status);
}

export function canRequestReturn(
  status: OrderStatus,
  deliveredAt: string | null | undefined,
  existingReturns: ReturnRequestRecord[] = [],
  nowMs: number = Date.now()
): { allowed: boolean; reason?: string; windowEndsAt?: string } {
  if (status !== "delivered") {
    return {
      allowed: false,
      reason: "Returns can only be requested once an order is Delivered.",
    };
  }

  const hasExisting = existingReturns.some((ret) => ret.status !== "rejected");
  if (hasExisting) {
    return {
      allowed: false,
      reason: "A return request already exists for this order.",
    };
  }

  if (!deliveredAt) {
    return {
      allowed: false,
      reason: "Delivery timestamp not recorded yet.",
    };
  }

  const deliveredMs = new Date(deliveredAt).getTime();
  if (Number.isNaN(deliveredMs)) {
    return {
      allowed: false,
      reason: "Invalid delivery date.",
    };
  }

  const windowMs =
    ORDER_POLICY_CONFIG.returnWindowDays * 24 * 60 * 60 * 1000;
  const expiresMs = deliveredMs + windowMs;
  const windowEndsAt = new Date(expiresMs).toISOString();

  if (nowMs > expiresMs) {
    return {
      allowed: false,
      reason: `The ${ORDER_POLICY_CONFIG.returnWindowDays}-day return window has closed.`,
      windowEndsAt,
    };
  }

  return { allowed: true, windowEndsAt };
}
