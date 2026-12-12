import { NextResponse } from "next/server";
import { UPLOAD_CONFIG } from "@/lib/config/commerce";
import { AdminAuthError, requireAdminUser } from "@/lib/security/adminAuth";
import {
  checkRateLimit,
  formatRetryAfterMessage,
} from "@/lib/security/rateLimit";
import { validateAdminImageUpload } from "@/lib/security/uploadValidation";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { isSupabaseError } from "@/lib/supabase/env";

export async function POST(request: Request) {
  try {
    const admin = await requireAdminUser();

    const limit = checkRateLimit(`admin_upload:${admin.userId}`, {
      maxRequests: 25,
      windowMs: 60_000,
    });
    if (!limit.allowed) {
      return NextResponse.json(
        { error: formatRetryAfterMessage(limit.retryAfterSeconds) },
        { status: 429 }
      );
    }

    const formData = await request.formData();
    const file = formData.get("file");
    const rawFolder = String(formData.get("folder") ?? "products");
    const folder =
      rawFolder === "banners" || rawFolder === "categories"
        ? rawFolder
        : "products";

    if (!(file instanceof File)) {
      return NextResponse.json(
        { error: "Image file is required." },
        { status: 400 }
      );
    }

    const validation = validateAdminImageUpload({
      mimeType: file.type,
      sizeBytes: file.size,
      originalName: file.name,
      folder,
    });

    if (!validation.ok) {
      return NextResponse.json({ error: validation.error }, { status: 400 });
    }

    const bytes = new Uint8Array(await file.arrayBuffer());
    const supabaseAdmin = createSupabaseAdminClient();

    const { error: uploadErr } = await supabaseAdmin.storage
      .from(UPLOAD_CONFIG.productImagesBucket)
      .upload(validation.safePath, bytes, {
        contentType: validation.contentType,
        upsert: false,
      });

    if (uploadErr) {
      return NextResponse.json(
        {
          error: `${uploadErr.message} (Ensure the '${UPLOAD_CONFIG.productImagesBucket}' bucket is created — see docs/SUPABASE_SETUP.md).`,
        },
        { status: 400 }
      );
    }

    const {
      data: { publicUrl },
    } = supabaseAdmin.storage
      .from(UPLOAD_CONFIG.productImagesBucket)
      .getPublicUrl(validation.safePath);

    return NextResponse.json({
      ok: true,
      path: validation.safePath,
      url: publicUrl,
    });
  } catch (err) {
    if (err instanceof AdminAuthError) {
      return NextResponse.json({ error: err.message }, { status: err.statusCode });
    }
    if (isSupabaseError(err)) {
      return NextResponse.json(
        { configured: false, error: err.message },
        { status: 503 }
      );
    }
    return NextResponse.json(
      { error: "Image upload failed." },
      { status: 500 }
    );
  }
}
