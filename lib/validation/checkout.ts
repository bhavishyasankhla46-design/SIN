import { z } from "zod";
import {
  INDIAN_STATES_AND_UTS,
  normalizeIndianPhone,
} from "@/lib/constants/india";
import {
  INDIAN_GSTIN_REGEX,
  INDIAN_MOBILE_REGEX,
  INDIAN_PINCODE_REGEX,
} from "./auth";

export const checkoutCustomerSchema = z.object({
  fullName: z
    .string()
    .trim()
    .min(2, "Customer full name must be at least 2 characters.")
    .max(100, "Customer full name is too long."),
  email: z
    .string()
    .trim()
    .min(1, "Email address is required for order updates.")
    .max(254, "Email address is too long.")
    .email("Enter a valid email address."),
  phone: z
    .string()
    .trim()
    .transform((val) => normalizeIndianPhone(val))
    .refine(
      (val) => INDIAN_MOBILE_REGEX.test(val),
      "Enter a valid 10-digit Indian mobile number (starting with 6–9)."
    ),
});

export const checkoutAddressSchema = z.object({
  fullName: z
    .string()
    .trim()
    .min(2, "Recipient full name must be at least 2 characters.")
    .max(100, "Recipient name is too long."),
  phone: z
    .string()
    .trim()
    .transform((val) => normalizeIndianPhone(val))
    .refine(
      (val) => INDIAN_MOBILE_REGEX.test(val),
      "Enter a valid 10-digit Indian mobile number (starting with 6–9)."
    ),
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
      (val) => (INDIAN_STATES_AND_UTS as readonly string[]).includes(val),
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
});

export const createCheckoutOrderSchema = z
  .object({
    customer: checkoutCustomerSchema,
    shippingAddress: checkoutAddressSchema,
    billingSameAsShipping: z.boolean().default(true),
    billingAddress: checkoutAddressSchema.optional(),
    shippingMethod: z.enum(["standard", "express"]),
    paymentMethod: z.enum(["razorpay", "cod"]),
    instrumentHint: z.enum(["upi", "card", "netbanking"]).optional(),
    couponCode: z.string().trim().max(40).nullable().optional(),
    notes: z.string().trim().max(500).optional().default(""),
    saveAddress: z.boolean().optional().default(false),
  })
  .refine(
    (data) => data.billingSameAsShipping || Boolean(data.billingAddress),
    {
      message: "Billing address details are required when different from shipping.",
      path: ["billingAddress"],
    }
  );

export const verifyRazorpayPaymentSchema = z.object({
  orderId: z.string().uuid(),
  razorpayOrderId: z.string().min(1),
  razorpayPaymentId: z.string().min(1),
  razorpaySignature: z.string().min(1),
});

export const recordPaymentFailureSchema = z.object({
  orderId: z.string().uuid(),
  razorpayOrderId: z.string().optional(),
  razorpayPaymentId: z.string().optional(),
  reason: z.string().max(400).optional(),
  markCancelled: z.boolean().optional().default(false),
});
