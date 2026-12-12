"use server";

import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { isSupabaseConfigured } from "@/lib/supabase/env";
import { createSupabasePublicServerClient } from "@/lib/supabase/server";
import type { NewsletterActionState } from "@/types";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * Server action for newsletter signup backed by Supabase `newsletter_subscribers`.
 * Returns a clear configuration error if Supabase env vars are missing.
 */
export async function subscribeNewsletterAction(
  _prevState: NewsletterActionState,
  formData: FormData
): Promise<NewsletterActionState> {
  const rawEmail = formData.get("email");
  const email =
    typeof rawEmail === "string" ? rawEmail.trim().toLowerCase() : "";

  if (!email) {
    return {
      status: "error",
      message: "Please enter your email address to subscribe.",
    };
  }

  if (email.length > 254 || !EMAIL_PATTERN.test(email)) {
    return {
      status: "error",
      message:
        "Please enter a valid email address (for example, name@domain.in).",
    };
  }

  const clientIp = await getClientIp();
  const limit = checkRateLimit(`newsletter:${clientIp}`, {
    maxRequests: 5,
    windowMs: 10 * 60 * 1000,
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
        "Newsletter database is not connected yet. Configure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in .env.local.",
    };
  }

  try {
    const supabase = createSupabasePublicServerClient();
    const { error } = await supabase.from("newsletter_subscribers").insert({
      email,
      locale: "en-IN",
      source: "web",
    });

    if (error) {
      if (error.code === "23505") {
        return {
          status: "success",
          submittedEmail: email,
          message: `${email} is already subscribed to the VELZORA Dispatch.`,
        };
      }
      return {
        status: "error",
        message: `Could not subscribe right now: ${error.message}`,
      };
    }

    return {
      status: "success",
      submittedEmail: email,
      message: `Thank you — ${email} has been subscribed to the VELZORA Dispatch.`,
    };
  } catch (err) {
    return {
      status: "error",
      message:
        err instanceof Error
          ? err.message
          : "Unable to connect to Supabase right now.",
    };
  }
}
