"use server";

import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { isSupabaseConfigured } from "@/lib/supabase/env";
import { createSupabasePublicServerClient } from "@/lib/supabase/server";
import { zodToFieldErrors } from "@/lib/validation/auth";
import { contactMessageSchema } from "@/lib/validation/contact";
import type { FormActionState } from "@/types";

export async function submitContactAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  const parsed = contactMessageSchema.safeParse({
    name: String(formData.get("name") ?? ""),
    email: String(formData.get("email") ?? ""),
    phone: String(formData.get("phone") ?? ""),
    subject: String(formData.get("subject") ?? ""),
    orderNumber: String(formData.get("orderNumber") ?? ""),
    message: String(formData.get("message") ?? ""),
  });

  if (!parsed.success) {
    return {
      status: "error",
      message: "Please review the highlighted fields.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  const clientIp = await getClientIp();
  const limit = checkRateLimit(`contact:${clientIp}`, {
    maxRequests: 5,
    windowMs: 15 * 60 * 1000,
  });
  if (!limit.allowed) {
    return {
      status: "error",
      message: formatRetryAfterMessage(limit.retryAfterSeconds),
    };
  }

  if (!isSupabaseConfigured()) {
    return {
      status: "error",
      message:
        "Contact database is not connected yet. Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local (and run migration 0006_contact_messages.sql) to store inquiries.",
    };
  }

  try {
    const supabase = createSupabasePublicServerClient();
    const { error } = await supabase.from("contact_messages").insert({
      name: parsed.data.name,
      email: parsed.data.email,
      phone: parsed.data.phone || null,
      subject: parsed.data.subject,
      order_number: parsed.data.orderNumber || null,
      message: parsed.data.message,
      locale: "en-IN",
    });

    if (error) {
      return {
        status: "error",
        message: `Could not submit inquiry: ${error.message}`,
      };
    }

    return {
      status: "success",
      message:
        "Thank you — your message has been recorded in our support desk. A concierge specialist will reply to your email.",
    };
  } catch (err) {
    return {
      status: "error",
      message:
        err instanceof Error
          ? err.message
          : "Unable to connect to the support database right now.",
    };
  }
}
