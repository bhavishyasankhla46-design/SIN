"use server";

import { redirect } from "next/navigation";
import { isSafeRedirectPath } from "@/lib/constants/india";
import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { isSupabaseConfigured } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import {
  forgotPasswordSchema,
  loginSchema,
  registerSchema,
  resetPasswordSchema,
  zodToFieldErrors,
} from "@/lib/validation/auth";
import type { FormActionState } from "@/types";

function getSiteOrigin(): string {
  return (
    process.env.NEXT_PUBLIC_SITE_URL?.trim().replace(/\/+$/, "") ||
    "http://localhost:3000"
  );
}

export async function loginAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return {
      status: "error",
      message:
        "Supabase is not configured. Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY to .env.local.",
    };
  }

  const raw = {
    email: String(formData.get("email") ?? ""),
    password: String(formData.get("password") ?? ""),
  };
  const nextPath = isSafeRedirectPath(String(formData.get("next") ?? "/account"));

  const parsed = loginSchema.safeParse(raw);
  if (!parsed.success) {
    return {
      status: "error",
      message: "Please review the highlighted fields.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  const ip = await getClientIp();
  const limit = checkRateLimit(
    `auth:login:${ip}:${parsed.data.email.toLowerCase()}`,
    { maxRequests: 8, windowMs: 15 * 60 * 1000 }
  );
  if (!limit.allowed) {
    return {
      status: "error",
      message: formatRetryAfterMessage(limit.retryAfterSeconds),
    };
  }

  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.signInWithPassword({
    email: parsed.data.email,
    password: parsed.data.password,
  });

  if (error) {
    return {
      status: "error",
      message: error.message,
    };
  }

  redirect(nextPath);
}

export async function registerAction(
  _prevState: FormActionState<{ email?: string }>,
  formData: FormData
): Promise<FormActionState<{ email?: string }>> {
  if (!isSupabaseConfigured()) {
    return {
      status: "error",
      message:
        "Supabase is not configured. Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY to .env.local.",
    };
  }

  const raw = {
    fullName: String(formData.get("fullName") ?? ""),
    email: String(formData.get("email") ?? ""),
    phone: String(formData.get("phone") ?? ""),
    password: String(formData.get("password") ?? ""),
    confirmPassword: String(formData.get("confirmPassword") ?? ""),
  };

  const parsed = registerSchema.safeParse(raw);
  if (!parsed.success) {
    return {
      status: "error",
      message: "Please fix the highlighted fields.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  const ip = await getClientIp();
  const limit = checkRateLimit(`auth:register:${ip}`, {
    maxRequests: 5,
    windowMs: 15 * 60 * 1000,
  });
  if (!limit.allowed) {
    return {
      status: "error",
      message: formatRetryAfterMessage(limit.retryAfterSeconds),
    };
  }

  const supabase = await createSupabaseServerClient();
  const siteUrl = getSiteOrigin();

  const { data, error } = await supabase.auth.signUp({
    email: parsed.data.email,
    password: parsed.data.password,
    options: {
      data: {
        full_name: parsed.data.fullName,
        phone: parsed.data.phone || null,
      },
      emailRedirectTo: `${siteUrl}/auth/callback?next=/account`,
    },
  });

  if (error) {
    return {
      status: "error",
      message: error.message,
    };
  }

  // If Supabase auto-confirmed the session (e.g. confirmations off), sync phone & go to /account
  if (data.session && data.user) {
    if (parsed.data.phone) {
      await supabase
        .from("profiles")
        .update({
          full_name: parsed.data.fullName,
          phone: parsed.data.phone,
        })
        .eq("id", data.user.id);
    }
    redirect("/account");
  }

  return {
    status: "success",
    message: `Verification link sent to ${parsed.data.email}. Please verify your email before signing in.`,
    data: { email: parsed.data.email },
  };
}

export async function resendVerificationAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return {
      status: "error",
      message: "Supabase is not configured.",
    };
  }

  const email = String(formData.get("email") ?? "").trim().toLowerCase();
  if (!email) {
    return {
      status: "error",
      message: "Enter your email address first to resend verification.",
    };
  }

  const ip = await getClientIp();
  const limit = checkRateLimit(`auth:resend:${ip}:${email}`, {
    maxRequests: 3,
    windowMs: 10 * 60 * 1000,
  });
  if (!limit.allowed) {
    return {
      status: "error",
      message: formatRetryAfterMessage(limit.retryAfterSeconds),
    };
  }

  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.resend({
    type: "signup",
    email,
    options: {
      emailRedirectTo: `${getSiteOrigin()}/auth/callback?next=/account`,
    },
  });

  if (error) {
    return { status: "error", message: error.message };
  }

  return {
    status: "success",
    message: `A fresh verification link has been sent to ${email}.`,
  };
}

export async function forgotPasswordAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return {
      status: "error",
      message:
        "Supabase is not configured. Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY to .env.local.",
    };
  }

  const raw = {
    email: String(formData.get("email") ?? ""),
  };

  const parsed = forgotPasswordSchema.safeParse(raw);
  if (!parsed.success) {
    return {
      status: "error",
      message: "Please enter a valid email address.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  const ip = await getClientIp();
  const limit = checkRateLimit(
    `auth:forgot:${ip}:${parsed.data.email.toLowerCase()}`,
    { maxRequests: 4, windowMs: 15 * 60 * 1000 }
  );
  if (!limit.allowed) {
    return {
      status: "error",
      message: formatRetryAfterMessage(limit.retryAfterSeconds),
    };
  }

  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.resetPasswordForEmail(
    parsed.data.email,
    {
      redirectTo: `${getSiteOrigin()}/auth/callback?next=/auth/reset-password`,
    }
  );

  if (error) {
    return {
      status: "error",
      message: error.message,
    };
  }

  return {
    status: "success",
    message:
      "If an account exists for that email address, a password reset link has been sent.",
  };
}

export async function resetPasswordAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return {
      status: "error",
      message: "Supabase is not configured.",
    };
  }

  const raw = {
    password: String(formData.get("password") ?? ""),
    confirmPassword: String(formData.get("confirmPassword") ?? ""),
  };

  const parsed = resetPasswordSchema.safeParse(raw);
  if (!parsed.success) {
    return {
      status: "error",
      message: "Please fix the highlighted fields.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return {
      status: "error",
      message:
        "Your reset session has expired. Please request a new password reset link.",
    };
  }

  const ip = await getClientIp();
  const limit = checkRateLimit(`auth:reset:${ip}:${user.id}`, {
    maxRequests: 5,
    windowMs: 15 * 60 * 1000,
  });
  if (!limit.allowed) {
    return {
      status: "error",
      message: formatRetryAfterMessage(limit.retryAfterSeconds),
    };
  }

  const { error } = await supabase.auth.updateUser({
    password: parsed.data.password,
  });

  if (error) {
    return { status: "error", message: error.message };
  }

  return {
    status: "success",
    message: "Your password has been updated successfully.",
  };
}

export async function logoutAction() {
  if (isSupabaseConfigured()) {
    const supabase = await createSupabaseServerClient();
    await supabase.auth.signOut();
  }
  redirect("/");
}
