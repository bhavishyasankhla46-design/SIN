import { z } from "zod";
import { normalizeIndianPhone } from "@/lib/constants/india";
import { INDIAN_MOBILE_REGEX } from "./auth";

export const contactMessageSchema = z.object({
  name: z
    .string()
    .trim()
    .min(2, "Please enter your full name (at least 2 characters).")
    .max(100, "Name is too long."),
  email: z
    .string()
    .trim()
    .min(1, "Email address is required.")
    .max(254, "Email address is too long.")
    .email("Enter a valid email address."),
  phone: z
    .string()
    .trim()
    .transform((val) => (val ? normalizeIndianPhone(val) : ""))
    .refine(
      (val) => val === "" || INDIAN_MOBILE_REGEX.test(val),
      "Enter a valid 10-digit Indian mobile number or leave blank."
    )
    .optional()
    .default(""),
  subject: z
    .string()
    .trim()
    .min(3, "Subject must be at least 3 characters.")
    .max(120, "Subject must be 120 characters or fewer."),
  orderNumber: z
    .string()
    .trim()
    .max(40, "Order number is too long.")
    .optional()
    .default(""),
  message: z
    .string()
    .trim()
    .min(10, "Please enter at least 10 characters in your message.")
    .max(2000, "Message must be 2000 characters or fewer."),
});

export type ContactMessageInput = z.infer<typeof contactMessageSchema>;
