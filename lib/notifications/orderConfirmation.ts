import "server-only";

import { formatINR } from "@/lib/format";

export interface OrderConfirmationEmailInput {
  orderId: string;
  orderNumber: string;
  recipientEmail: string;
  recipientName: string;
  totalAmount: number;
  paymentMethod: "razorpay" | "cod";
}

export interface OrderConfirmationEmailResult {
  sent: boolean;
  mode: "provider" | "placeholder";
  message: string;
}

/**
 * Server-side order confirmation email hook.
 * If an email provider key (e.g., RESEND_API_KEY) is not configured, safely runs
 * as a no-op placeholder without fabricating delivery confirmation.
 */
export async function sendOrderConfirmationEmailHook(
  input: OrderConfirmationEmailInput
): Promise<OrderConfirmationEmailResult> {
  const resendApiKey = process.env.RESEND_API_KEY?.trim();

  if (!resendApiKey) {
    console.info(
      `[VELZORA Email Hook Placeholder] Would send confirmation for order ${input.orderNumber} (${formatINR(input.totalAmount)}, method=${input.paymentMethod}) — no email provider configured.`
    );
    return {
      sent: false,
      mode: "placeholder",
      message:
        "Email provider is not configured (placeholder hook executed; configure RESEND_API_KEY in future setup to send customer receipts).",
    };
  }

  // Real provider hook point when RESEND_API_KEY is supplied in future phases
  console.info(
    `[VELZORA Email Hook] Provider key present for order ${input.orderNumber}.`
  );
  return {
    sent: false,
    mode: "placeholder",
    message:
      "Email template adapter ready; configure verified sender domain before enabling outbound mail.",
  };
}
