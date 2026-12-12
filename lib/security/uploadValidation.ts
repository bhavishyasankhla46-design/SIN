import crypto from "node:crypto";
import { UPLOAD_CONFIG } from "@/lib/config/commerce";

const MIME_TO_EXT: Record<string, string> = {
  "image/jpeg": "jpg",
  "image/png": "png",
  "image/webp": "webp",
};

export interface UploadValidationInput {
  mimeType: string;
  sizeBytes: number;
  originalName: string;
  folder?: "products" | "banners" | "categories";
}

export interface UploadValidationResult {
  ok: true;
  safePath: string;
  contentType: string;
}

export interface UploadValidationError {
  ok: false;
  error: string;
}

/**
 * Validates file type (JPEG/PNG/WebP), max file size (5 MB), and generates a safe UUID object key.
 * Prevents SVG/script uploads and path traversal attacks.
 */
export function validateAdminImageUpload(
  input: UploadValidationInput
): UploadValidationResult | UploadValidationError {
  const normalizedMime = input.mimeType.trim().toLowerCase();
  const ext = MIME_TO_EXT[normalizedMime];

  if (!ext) {
    return {
      ok: false,
      error: "Only JPEG, PNG, and WebP images are permitted.",
    };
  }

  if (
    !Number.isFinite(input.sizeBytes) ||
    input.sizeBytes <= 0 ||
    input.sizeBytes > UPLOAD_CONFIG.maxFileSizeBytes
  ) {
    return {
      ok: false,
      error: "Image file size must be between 1 byte and 5 MB.",
    };
  }

  const safeFolder = input.folder ?? "products";
  const baseName = input.originalName
    .split(/[/\\]/)
    .pop()
    ?.replace(/\.[^.]+$/, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 32);

  const safeSlug = baseName || "asset";
  const safePath = `${safeFolder}/${safeSlug}-${crypto.randomUUID()}.${ext}`;

  return {
    ok: true,
    safePath,
    contentType: normalizedMime,
  };
}
