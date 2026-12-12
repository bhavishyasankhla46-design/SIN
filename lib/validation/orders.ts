import { z } from "zod";

export const cancellationRequestSchema = z.object({
  orderId: z.string().uuid(),
  reason: z
    .string()
    .trim()
    .min(10, "Please explain your cancellation reason (at least 10 characters).")
    .max(500, "Reason must be 500 characters or fewer."),
});

export const returnRequestSchema = z.object({
  orderId: z.string().uuid(),
  reason: z
    .string()
    .trim()
    .min(10, "Please describe why you are returning this order (at least 10 characters).")
    .max(500, "Reason must be 500 characters or fewer."),
});
