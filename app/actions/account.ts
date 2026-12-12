"use server";

import { revalidatePath } from "next/cache";
import {
  checkRateLimit,
  formatRetryAfterMessage,
  getClientIp,
} from "@/lib/security/rateLimit";
import { isSupabaseConfigured } from "@/lib/supabase/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import {
  addressSchema,
  changePasswordSchema,
  profileUpdateSchema,
  zodToFieldErrors,
} from "@/lib/validation/auth";
import type { FormActionState } from "@/types";

export async function updateProfileAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return { status: "error", message: "Supabase is not configured." };
  }

  const raw = {
    fullName: String(formData.get("fullName") ?? ""),
    phone: String(formData.get("phone") ?? ""),
  };

  const parsed = profileUpdateSchema.safeParse(raw);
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
    return { status: "error", message: "Please sign in to update your profile." };
  }

  const { error } = await supabase
    .from("profiles")
    .update({
      full_name: parsed.data.fullName,
      phone: parsed.data.phone || null,
    })
    .eq("id", user.id);

  if (error) {
    return { status: "error", message: error.message };
  }

  await supabase.auth.updateUser({
    data: {
      full_name: parsed.data.fullName,
      phone: parsed.data.phone || null,
    },
  });

  revalidatePath("/account");
  return {
    status: "success",
    message: "Profile updated successfully.",
  };
}

export async function changePasswordAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return { status: "error", message: "Supabase is not configured." };
  }

  const raw = {
    currentPassword: String(formData.get("currentPassword") ?? ""),
    newPassword: String(formData.get("newPassword") ?? ""),
    confirmNewPassword: String(formData.get("confirmNewPassword") ?? ""),
  };

  const parsed = changePasswordSchema.safeParse(raw);
  if (!parsed.success) {
    return {
      status: "error",
      message: "Please review the highlighted password fields.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user || !user.email) {
    return { status: "error", message: "Authentication required." };
  }

  const ip = await getClientIp();
  const limit = checkRateLimit(`account:pw:${ip}:${user.id}`, {
    maxRequests: 5,
    windowMs: 15 * 60 * 1000,
  });
  if (!limit.allowed) {
    return {
      status: "error",
      message: formatRetryAfterMessage(limit.retryAfterSeconds),
    };
  }

  // Re-authenticate current password before permitting update
  const { error: verifyErr } = await supabase.auth.signInWithPassword({
    email: user.email,
    password: parsed.data.currentPassword,
  });

  if (verifyErr) {
    return {
      status: "error",
      message: "Current password is incorrect.",
      fieldErrors: { currentPassword: "Current password is incorrect." },
    };
  }

  const { error: updateErr } = await supabase.auth.updateUser({
    password: parsed.data.newPassword,
  });

  if (updateErr) {
    return { status: "error", message: updateErr.message };
  }

  return {
    status: "success",
    message: "Password changed successfully.",
  };
}

export async function saveAddressAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return { status: "error", message: "Supabase is not configured." };
  }

  const addressId = String(formData.get("addressId") ?? "").trim();
  const raw = {
    label: String(formData.get("label") ?? "Home"),
    fullName: String(formData.get("fullName") ?? ""),
    phone: String(formData.get("phone") ?? ""),
    line1: String(formData.get("line1") ?? ""),
    line2: String(formData.get("line2") ?? ""),
    landmark: String(formData.get("landmark") ?? ""),
    city: String(formData.get("city") ?? ""),
    state: String(formData.get("state") ?? ""),
    postalCode: String(formData.get("postalCode") ?? ""),
    gstin: String(formData.get("gstin") ?? ""),
    isDefault: formData.get("isDefault") === "on",
  };

  const parsed = addressSchema.safeParse(raw);
  if (!parsed.success) {
    return {
      status: "error",
      message: "Please fix the highlighted address fields.",
      fieldErrors: zodToFieldErrors(parsed.error),
    };
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return { status: "error", message: "Please sign in to save addresses." };
  }

  // Check if user has any existing addresses; first address defaults automatically
  const { count } = await supabase
    .from("addresses")
    .select("id", { count: "exact", head: true })
    .eq("user_id", user.id);

  const shouldBeDefault =
    parsed.data.isDefault || (!addressId && (count ?? 0) === 0);

  if (shouldBeDefault) {
    await supabase
      .from("addresses")
      .update({ is_default: false })
      .eq("user_id", user.id);
  }

  const payload = {
    label: parsed.data.label,
    full_name: parsed.data.fullName,
    phone: parsed.data.phone,
    line1: parsed.data.line1,
    line2: parsed.data.line2 || null,
    landmark: parsed.data.landmark || null,
    city: parsed.data.city,
    state: parsed.data.state,
    postal_code: parsed.data.postalCode,
    country_code: "IN",
    gstin: parsed.data.gstin || null,
    is_default: shouldBeDefault,
  };

  if (addressId) {
    const { error } = await supabase
      .from("addresses")
      .update(payload)
      .eq("id", addressId)
      .eq("user_id", user.id);

    if (error) {
      return { status: "error", message: error.message };
    }
  } else {
    const { error } = await supabase.from("addresses").insert({
      user_id: user.id,
      ...payload,
    });

    if (error) {
      return { status: "error", message: error.message };
    }
  }

  revalidatePath("/account");
  return {
    status: "success",
    message: addressId ? "Address updated." : "Address added.",
  };
}

export async function deleteAddressAction(
  addressId: string
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return { status: "error", message: "Supabase is not configured." };
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return { status: "error", message: "Authentication required." };
  }

  const { data: target } = await supabase
    .from("addresses")
    .select("is_default")
    .eq("id", addressId)
    .eq("user_id", user.id)
    .maybeSingle();

  const { error } = await supabase
    .from("addresses")
    .delete()
    .eq("id", addressId)
    .eq("user_id", user.id);

  if (error) {
    return { status: "error", message: error.message };
  }

  if (target?.is_default) {
    const { data: nextRow } = await supabase
      .from("addresses")
      .select("id")
      .eq("user_id", user.id)
      .order("created_at", { ascending: false })
      .limit(1)
      .maybeSingle();

    if (nextRow) {
      await supabase
        .from("addresses")
        .update({ is_default: true })
        .eq("id", nextRow.id)
        .eq("user_id", user.id);
    }
  }

  revalidatePath("/account");
  return { status: "success", message: "Address removed." };
}

export async function setDefaultAddressAction(
  addressId: string
): Promise<FormActionState> {
  if (!isSupabaseConfigured()) {
    return { status: "error", message: "Supabase is not configured." };
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return { status: "error", message: "Authentication required." };
  }

  await supabase
    .from("addresses")
    .update({ is_default: false })
    .eq("user_id", user.id);

  const { error } = await supabase
    .from("addresses")
    .update({ is_default: true })
    .eq("id", addressId)
    .eq("user_id", user.id);

  if (error) {
    return { status: "error", message: error.message };
  }

  revalidatePath("/account");
  return { status: "success", message: "Default address updated." };
}
