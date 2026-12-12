import "server-only";

import crypto from "node:crypto";
import {
  getRazorpayServerCredentials,
  getRazorpayWebhookSecret,
} from "./env";

export interface RazorpayOrderCreateInput {
  amountPaise: number;
  receipt: string;
  notes?: Record<string, string>;
}

export interface RazorpayOrderResponse {
  id: string;
  entity: "order";
  amount: number;
  amount_paid: number;
  amount_due: number;
  currency: string;
  receipt: string;
  status: string;
  attempts: number;
  created_at: number;
}

export interface RazorpayPaymentFetchResponse {
  id: string;
  order_id: string;
  amount: number;
  currency: string;
  status: string;
  method?: string;
  email?: string;
  contact?: string;
  error_code?: string | null;
  error_description?: string | null;
}

/**
 * Constant-time hex signature comparison.
 */
function timingSafeEqualHex(expectedHex: string, actualHex: string): boolean {
  const normalizedActual = actualHex.trim().toLowerCase();
  const normalizedExpected = expectedHex.trim().toLowerCase();
  if (
    normalizedActual.length === 0 ||
    normalizedActual.length !== normalizedExpected.length
  ) {
    return false;
  }
  const a = Buffer.from(normalizedExpected, "utf8");
  const b = Buffer.from(normalizedActual, "utf8");
  return crypto.timingSafeEqual(a, b);
}

/**
 * Creates a Razorpay Test Mode order using server-calculated paise amount.
 */
export async function createRazorpayTestOrder(
  input: RazorpayOrderCreateInput
): Promise<RazorpayOrderResponse> {
  const { keyId, keySecret } = getRazorpayServerCredentials();

  if (!Number.isInteger(input.amountPaise) || input.amountPaise < 100) {
    throw new Error(
      "Order total must be at least ₹1.00 (100 paise) for Razorpay payments."
    );
  }

  const authHeader = Buffer.from(`${keyId}:${keySecret}`, "utf8").toString(
    "base64"
  );

  const response = await fetch("https://api.razorpay.com/v1/orders", {
    method: "POST",
    headers: {
      Authorization: `Basic ${authHeader}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      amount: input.amountPaise,
      currency: "INR",
      receipt: input.receipt,
      payment_capture: 1,
      notes: input.notes ?? {},
    }),
    cache: "no-store",
  });

  const json = (await response.json()) as
    | RazorpayOrderResponse
    | { error?: { description?: string; code?: string } };

  if (!response.ok || !("id" in json)) {
    const desc =
      "error" in json && json.error?.description
        ? json.error.description
        : `Razorpay order creation failed with status ${response.status}.`;
    throw new Error(desc);
  }

  return json;
}

/**
 * Verifies the HMAC-SHA256 payment signature returned by Razorpay Checkout callback.
 * Does NOT mark the order paid by itself; webhooks remain the source of truth.
 */
export function verifyRazorpayCheckoutSignature(params: {
  razorpayOrderId: string;
  razorpayPaymentId: string;
  razorpaySignature: string;
}): boolean {
  const { keySecret } = getRazorpayServerCredentials();
  const payload = `${params.razorpayOrderId}|${params.razorpayPaymentId}`;
  const expected = crypto
    .createHmac("sha256", keySecret)
    .update(payload)
    .digest("hex");

  return timingSafeEqualHex(expected, params.razorpaySignature);
}

/**
 * Verifies Razorpay's `x-razorpay-signature` header against the exact raw request body.
 */
export function verifyRazorpayWebhookSignature(
  rawBody: string,
  headerSignature: string
): boolean {
  const webhookSecret = getRazorpayWebhookSecret();
  const expected = crypto
    .createHmac("sha256", webhookSecret)
    .update(rawBody)
    .digest("hex");

  return timingSafeEqualHex(expected, headerSignature);
}

/**
 * Fetches Razorpay payment metadata (`method`, `status`) on the server when enriching records.
 */
export async function fetchRazorpayPaymentDetails(
  paymentId: string
): Promise<RazorpayPaymentFetchResponse | null> {
  try {
    const { keyId, keySecret } = getRazorpayServerCredentials();
    const authHeader = Buffer.from(`${keyId}:${keySecret}`, "utf8").toString(
      "base64"
    );

    const response = await fetch(
      `https://api.razorpay.com/v1/payments/${encodeURIComponent(paymentId)}`,
      {
        headers: {
          Authorization: `Basic ${authHeader}`,
        },
        cache: "no-store",
      }
    );

    if (!response.ok) return null;
    return (await response.json()) as RazorpayPaymentFetchResponse;
  } catch {
    return null;
  }
}
