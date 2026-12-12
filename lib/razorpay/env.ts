import { COD_CONFIG } from "@/lib/config/commerce";
import { getMissingSupabasePublicVars } from "@/lib/supabase/env";
import type { CheckoutConfigSnapshot } from "@/types";

export class RazorpayConfigError extends Error {
  readonly code:
    | "RAZORPAY_NOT_CONFIGURED"
    | "RAZORPAY_LIVE_KEY_BLOCKED"
    | "RAZORPAY_WEBHOOK_NOT_CONFIGURED";
  readonly missingVars: string[];

  constructor(
    code:
      | "RAZORPAY_NOT_CONFIGURED"
      | "RAZORPAY_LIVE_KEY_BLOCKED"
      | "RAZORPAY_WEBHOOK_NOT_CONFIGURED",
    message: string,
    missingVars: string[] = []
  ) {
    super(message);
    this.name = "RazorpayConfigError";
    this.code = code;
    this.missingVars = missingVars;
  }
}

function isRealValue(
  value: string | undefined,
  placeholderMarker: string
): boolean {
  if (!value) return false;
  const trimmed = value.trim();
  if (!trimmed) return false;
  return !trimmed.includes(placeholderMarker);
}

/**
 * Inspects public + server Razorpay environment variables in TEST MODE ONLY.
 * Live keys (`rzp_live_*`) are explicitly blocked in this build.
 * Never returns `RAZORPAY_KEY_SECRET` or `RAZORPAY_WEBHOOK_SECRET`.
 */
export function getCheckoutConfigSnapshot(): CheckoutConfigSnapshot {
  const missingSupabaseVars = getMissingSupabasePublicVars();
  const rawKeyId = process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID?.trim() ?? "";
  const rawKeySecret = process.env.RAZORPAY_KEY_SECRET?.trim() ?? "";
  const rawWebhookSecret = process.env.RAZORPAY_WEBHOOK_SECRET?.trim() ?? "";

  const liveKeyBlocked = rawKeyId.startsWith("rzp_live_");
  const hasValidTestKeyId =
    !liveKeyBlocked &&
    isRealValue(rawKeyId, "your_key_id") &&
    rawKeyId.startsWith("rzp_test_");

  const hasValidKeySecret = isRealValue(
    rawKeySecret,
    "your_razorpay_key_secret"
  );
  const hasValidWebhookSecret = isRealValue(
    rawWebhookSecret,
    "your_razorpay_webhook_secret"
  );

  const missingRazorpayVars: string[] = [];
  if (!hasValidTestKeyId) {
    missingRazorpayVars.push("NEXT_PUBLIC_RAZORPAY_KEY_ID");
  }
  if (!hasValidKeySecret) {
    missingRazorpayVars.push("RAZORPAY_KEY_SECRET");
  }
  if (!hasValidWebhookSecret) {
    missingRazorpayVars.push("RAZORPAY_WEBHOOK_SECRET");
  }

  return {
    supabaseConfigured: missingSupabaseVars.length === 0,
    razorpayConfigured:
      !liveKeyBlocked && hasValidTestKeyId && hasValidKeySecret,
    testModeOnly: true,
    liveKeyBlocked,
    razorpayKeyId: hasValidTestKeyId ? rawKeyId : null,
    missingRazorpayVars,
    missingSupabaseVars,
    webhookConfigured: hasValidWebhookSecret,
    codEnabled: COD_CONFIG.enabled,
    codMaxOrderValue: COD_CONFIG.maxOrderValue,
    codInitialStatus: COD_CONFIG.initialOrderStatus,
  };
}

export function getRazorpayServerCredentials(): {
  keyId: string;
  keySecret: string;
} {
  if (typeof window !== "undefined") {
    throw new Error(
      "Security violation: Razorpay secret credentials cannot be accessed in browser code."
    );
  }

  const snapshot = getCheckoutConfigSnapshot();
  if (snapshot.liveKeyBlocked) {
    throw new RazorpayConfigError(
      "RAZORPAY_LIVE_KEY_BLOCKED",
      "Live Razorpay keys (rzp_live_*) are disabled. VELZORA checkout is restricted to Razorpay Test Mode (rzp_test_*) only."
    );
  }

  if (!snapshot.razorpayConfigured || !snapshot.razorpayKeyId) {
    throw new RazorpayConfigError(
      "RAZORPAY_NOT_CONFIGURED",
      `Razorpay test mode is not configured. Set ${snapshot.missingRazorpayVars.join(", ")} in .env.local (see docs/RAZORPAY_SETUP.md).`,
      snapshot.missingRazorpayVars
    );
  }

  return {
    keyId: snapshot.razorpayKeyId,
    keySecret: process.env.RAZORPAY_KEY_SECRET!.trim(),
  };
}

export function getRazorpayWebhookSecret(): string {
  if (typeof window !== "undefined") {
    throw new Error(
      "Security violation: Razorpay webhook secret cannot be accessed in browser code."
    );
  }

  const raw = process.env.RAZORPAY_WEBHOOK_SECRET;
  if (!isRealValue(raw, "your_razorpay_webhook_secret")) {
    throw new RazorpayConfigError(
      "RAZORPAY_WEBHOOK_NOT_CONFIGURED",
      "RAZORPAY_WEBHOOK_SECRET is missing in server environment.",
      ["RAZORPAY_WEBHOOK_SECRET"]
    );
  }

  return raw!.trim();
}
