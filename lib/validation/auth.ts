import { z } from "zod";
import {
  INDIAN_STATES_AND_UTS,
  normalizeIndianPhone,
} from "@/lib/constants/india";

export const INDIAN_MOBILE_REGEX = /^[6-9][0-9]{9}$/;
export const INDIAN_PINCODE_REGEX = /^[1-9][0-9]{5}$/;
export const INDIAN_GSTIN_REGEX =
  /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$/;

const emailField = z
  .string()
  .trim()
  .min(1, "Email address is required.")
  .max(254, "Email address is too long.")
  .email("Enter a valid email address.");

const passwordField = z
  .string()
  .min(8, "Password must be at least 8 characters.")
  .max(128, "Password is too long.")
  .regex(/[A-Za-z]/, "Password must contain at least one letter.")
  .regex(/[0-9]/, "Password must contain at least one number.");

const indianPhoneField = z
  .string()
  .trim()
  .transform((val) => normalizeIndianPhone(val))
  .refine(
    (val) => INDIAN_MOBILE_REGEX.test(val),
    "Enter a valid 10-digit Indian mobile number (starting with 6–9)."
  );

const optionalIndianPhoneField = z
  .string()
  .trim()
  .transform((val) => (val ? normalizeIndianPhone(val) : ""))
  .refine(
    (val) => val === "" || INDIAN_MOBILE_REGEX.test(val),
    "Enter a valid 10-digit Indian mobile number (starting with 6–9)."
  );

export const loginSchema = z.object({
  email: emailField,
  password: z.string().min(1, "Password is required."),
});

export const registerSchema = z
  .object({
    fullName: z
      .string()
      .trim()
      .min(2, "Full name must be at least 2 characters.")
      .max(100, "Full name is too long."),
    email: emailField,
    phone: optionalIndianPhoneField,
    password: passwordField,
    confirmPassword: z.string().min(1, "Please confirm your password."),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match.",
    path: ["confirmPassword"],
  });

export const forgotPasswordSchema = z.object({
  email: emailField,
});

export const resetPasswordSchema = z
  .object({
    password: passwordField,
    confirmPassword: z.string().min(1, "Please confirm your new password."),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match.",
    path: ["confirmPassword"],
  });

export const profileUpdateSchema = z.object({
  fullName: z
    .string()
    .trim()
    .min(2, "Full name must be at least 2 characters.")
    .max(100, "Full name is too long."),
  phone: optionalIndianPhoneField,
});

export const changePasswordSchema = z
  .object({
    currentPassword: z.string().min(1, "Current password is required."),
    newPassword: passwordField,
    confirmNewPassword: z.string().min(1, "Please confirm your new password."),
  })
  .refine((data) => data.newPassword === data.confirmNewPassword, {
    message: "New passwords do not match.",
    path: ["confirmNewPassword"],
  })
  .refine((data) => data.currentPassword !== data.newPassword, {
    message: "New password must be different from your current password.",
    path: ["newPassword"],
  });

export const addressSchema = z.object({
  label: z
    .string()
    .trim()
    .min(1, "Address label is required.")
    .max(30, "Label must be 30 characters or less."),
  fullName: z
    .string()
    .trim()
    .min(2, "Recipient name must be at least 2 characters.")
    .max(100, "Recipient name is too long."),
  phone: indianPhoneField,
  line1: z
    .string()
    .trim()
    .min(5, "Address line 1 must be at least 5 characters.")
    .max(200, "Address line 1 is too long."),
  line2: z
    .string()
    .trim()
    .max(200, "Address line 2 is too long.")
    .optional()
    .default(""),
  landmark: z
    .string()
    .trim()
    .max(120, "Landmark is too long.")
    .optional()
    .default(""),
  city: z
    .string()
    .trim()
    .min(2, "City is required.")
    .max(80, "City name is too long."),
  state: z
    .string()
    .trim()
    .refine(
      (val) =>
        (INDIAN_STATES_AND_UTS as readonly string[]).includes(val),
      "Select a valid Indian State or Union Territory."
    ),
  postalCode: z
    .string()
    .trim()
    .regex(
      INDIAN_PINCODE_REGEX,
      "Enter a valid 6-digit Indian PIN code (cannot start with 0)."
    ),
  gstin: z
    .string()
    .trim()
    .toUpperCase()
    .refine(
      (val) => val === "" || INDIAN_GSTIN_REGEX.test(val),
      "Enter a valid 15-character GSTIN or leave blank."
    )
    .optional()
    .default(""),
  isDefault: z.boolean().optional().default(false),
});

export function zodToFieldErrors(error: z.ZodError): Record<string, string> {
  const flat = error.flatten().fieldErrors as Record<
    string,
    string[] | undefined
  >;
  const mapped: Record<string, string> = {};
  for (const [key, messages] of Object.entries(flat)) {
    if (messages && messages.length > 0) {
      mapped[key] = messages[0];
    }
  }
  return mapped;
}

export type LoginInput = z.infer<typeof loginSchema>;
export type RegisterInput = z.infer<typeof registerSchema>;
export type ForgotPasswordInput = z.infer<typeof forgotPasswordSchema>;
export type ResetPasswordInput = z.infer<typeof resetPasswordSchema>;
export type ProfileUpdateInput = z.infer<typeof profileUpdateSchema>;
export type ChangePasswordInput = z.infer<typeof changePasswordSchema>;
export type AddressInput = z.infer<typeof addressSchema>;
