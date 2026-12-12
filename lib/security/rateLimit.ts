import "server-only";

import { headers } from "next/headers";

interface RateLimitBucket {
  timestamps: number[];
}

const rateLimitStore = new Map<string, RateLimitBucket>();

export interface RateLimitOptions {
  maxRequests: number;
  windowMs: number;
}

export interface RateLimitResult {
  allowed: boolean;
  retryAfterSeconds: number;
  remaining: number;
}

/**
 * In-memory sliding-window rate limiter for auth Server Actions.
 * Note: For multi-instance/serverless production deployments, replace with
 * a shared store (e.g. Redis / Upstash) for global enforcement across workers.
 */
export function checkRateLimit(
  key: string,
  { maxRequests, windowMs }: RateLimitOptions
): RateLimitResult {
  const now = Date.now();
  const cutoff = now - windowMs;

  const existing = rateLimitStore.get(key);
  const recent = existing
    ? existing.timestamps.filter((ts) => ts > cutoff)
    : [];

  if (recent.length >= maxRequests) {
    const oldest = recent[0] ?? now;
    const retryAfterSeconds = Math.max(
      1,
      Math.ceil((oldest + windowMs - now) / 1000)
    );
    rateLimitStore.set(key, { timestamps: recent });
    return {
      allowed: false,
      retryAfterSeconds,
      remaining: 0,
    };
  }

  recent.push(now);
  rateLimitStore.set(key, { timestamps: recent });

  // Opportunistic cleanup to keep map bounded
  if (rateLimitStore.size > 5000) {
    for (const [bucketKey, bucket] of rateLimitStore.entries()) {
      if (bucket.timestamps.every((ts) => ts <= cutoff)) {
        rateLimitStore.delete(bucketKey);
      }
    }
  }

  return {
    allowed: true,
    retryAfterSeconds: 0,
    remaining: Math.max(0, maxRequests - recent.length),
  };
}

export async function getClientIp(): Promise<string> {
  const headerStore = await headers();
  const forwarded = headerStore.get("x-forwarded-for");
  if (forwarded) {
    return forwarded.split(",")[0].trim();
  }
  return headerStore.get("x-real-ip")?.trim() || "unknown";
}

export function formatRetryAfterMessage(seconds: number): string {
  if (seconds < 60) {
    return `Too many attempts. Please wait ${seconds} seconds and try again.`;
  }
  const minutes = Math.ceil(seconds / 60);
  return `Too many attempts. Please wait ${minutes} minute${minutes > 1 ? "s" : ""} and try again.`;
}
