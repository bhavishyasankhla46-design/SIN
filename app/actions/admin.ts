"use server";

import { revalidatePath } from "next/cache";
import { AdminAuthError, requireAdminUser } from "@/lib/security/adminAuth";
import { createSupabaseAdminClient } from "@/lib/supabase/admin";
import { isSupabaseError } from "@/lib/supabase/env";
import {
  adminBannerSchema,
  adminCancelDecisionSchema,
  adminCategorySchema,
  adminCouponSchema,
  adminInventoryUpdateSchema,
  adminOrderStatusUpdateSchema,
  adminProductSchema,
  adminReturnDecisionSchema,
  adminVariantSchema,
} from "@/lib/validation/admin";
import { zodToFieldErrors } from "@/lib/validation/auth";
import type { FormActionState } from "@/types";

function handleAdminActionError(err: unknown): FormActionState {
  if (err instanceof AdminAuthError) {
    return { status: "error", message: err.message };
  }
  if (isSupabaseError(err)) {
    return { status: "error", message: err.message };
  }
  return {
    status: "error",
    message:
      err instanceof Error ? err.message : "Administrative action failed.",
  };
}

export async function adminUpsertProductAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const parsed = adminProductSchema.safeParse({
      id: formData.get("id") ? String(formData.get("id")) : undefined,
      name: String(formData.get("name") ?? ""),
      slug: String(formData.get("slug") ?? ""),
      brand: String(formData.get("brand") ?? ""),
      categoryId: String(formData.get("categoryId") ?? ""),
      subcategoryId: String(formData.get("subcategoryId") ?? ""),
      shortDescription: String(formData.get("shortDescription") ?? ""),
      description: String(formData.get("description") ?? ""),
      price: formData.get("price"),
      originalPrice: formData.get("originalPrice"),
      hsnCode: String(formData.get("hsnCode") ?? ""),
      gstRatePercent: formData.get("gstRatePercent") ?? 12,
      badge: String(formData.get("badge") ?? ""),
      collectionsCsv: String(formData.get("collectionsCsv") ?? ""),
      isTrending: formData.get("isTrending") === "on",
      isActive: formData.get("isActive") !== "false" && formData.get("isActive") !== null
        ? formData.get("isActive") === "on" || formData.get("isActive") === "true"
        : false,
      isDemo: formData.get("isDemo") === "on",
      imageUrl: String(formData.get("imageUrl") ?? ""),
      imageAlt: String(formData.get("imageAlt") ?? ""),
      sku: formData.get("sku") ? String(formData.get("sku")) : undefined,
      size: formData.get("size") ? String(formData.get("size")) : undefined,
      color: formData.get("color") ? String(formData.get("color")) : undefined,
      initialStock:
        formData.get("initialStock") !== null
          ? formData.get("initialStock")
          : undefined,
    });

    if (!parsed.success) {
      return {
        status: "error",
        message: "Fix highlighted product fields.",
        fieldErrors: zodToFieldErrors(parsed.error),
      };
    }

    const d = parsed.data;
    const collections = d.collectionsCsv
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const supabaseAdmin = createSupabaseAdminClient();

    if (d.id) {
      const { error } = await supabaseAdmin
        .from("products")
        .update({
          name: d.name,
          slug: d.slug,
          brand: d.brand,
          category_id: d.categoryId,
          subcategory_id: d.subcategoryId,
          short_description: d.shortDescription,
          description: d.description,
          price: d.price,
          original_price: d.originalPrice,
          hsn_code: d.hsnCode || null,
          gst_rate_percent: d.gstRatePercent,
          badge: d.badge || null,
          collections,
          is_trending: d.isTrending,
          is_active: d.isActive,
          is_demo: d.isDemo,
        })
        .eq("id", d.id);

      if (error) return { status: "error", message: error.message };

      // Update primary image
      const { data: existingPrimary } = await supabaseAdmin
        .from("product_images")
        .select("id")
        .eq("product_id", d.id)
        .eq("is_primary", true)
        .maybeSingle();

      if (existingPrimary) {
        await supabaseAdmin
          .from("product_images")
          .update({ url: d.imageUrl, alt_text: d.imageAlt })
          .eq("id", existingPrimary.id);
      } else {
        await supabaseAdmin.from("product_images").insert({
          product_id: d.id,
          url: d.imageUrl,
          alt_text: d.imageAlt,
          sort_order: 0,
          is_primary: true,
        });
      }
    } else {
      const { data: created, error } = await supabaseAdmin
        .from("products")
        .insert({
          name: d.name,
          slug: d.slug,
          brand: d.brand,
          category_id: d.categoryId,
          subcategory_id: d.subcategoryId,
          short_description: d.shortDescription,
          description: d.description,
          price: d.price,
          original_price: d.originalPrice,
          hsn_code: d.hsnCode || null,
          gst_rate_percent: d.gstRatePercent,
          badge: d.badge || null,
          collections,
          is_trending: d.isTrending,
          is_active: d.isActive,
          is_demo: d.isDemo,
        })
        .select("id")
        .single();

      if (error || !created) {
        return {
          status: "error",
          message: error?.message ?? "Failed to create product.",
        };
      }

      await supabaseAdmin.from("product_images").insert({
        product_id: created.id,
        url: d.imageUrl,
        alt_text: d.imageAlt,
        sort_order: 0,
        is_primary: true,
      });

      const defaultSku =
        d.sku ||
        `${d.slug.slice(0, 12).toUpperCase().replace(/[^A-Z0-9]/g, "")}-STD`;
      const { data: variant } = await supabaseAdmin
        .from("product_variants")
        .insert({
          product_id: created.id,
          sku: defaultSku,
          size: d.size || "Standard",
          color: d.color || "Charcoal",
          color_hex: "#0B0908",
          is_active: true,
        })
        .select("id")
        .single();

      if (variant) {
        await supabaseAdmin.from("inventory").insert({
          variant_id: variant.id,
          quantity: d.initialStock ?? 10,
          low_stock_threshold: 5,
        });
      }
    }

    revalidatePath("/admin/products");
    revalidatePath("/admin/inventory");
    revalidatePath("/shop");
    revalidatePath("/");

    return {
      status: "success",
      message: d.id ? "Product updated." : "Product created with variant & stock.",
    };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminDeleteProductAction(
  productId: string
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const supabaseAdmin = createSupabaseAdminClient();
    const { error } = await supabaseAdmin
      .from("products")
      .delete()
      .eq("id", productId);

    if (error) {
      // Fall back safely to archiving if referenced by past order_items (ON DELETE RESTRICT)
      const { error: archiveErr } = await supabaseAdmin
        .from("products")
        .update({ is_active: false })
        .eq("id", productId);
      if (archiveErr) {
        return { status: "error", message: archiveErr.message };
      }
      revalidatePath("/admin/products");
      revalidatePath("/shop");
      return {
        status: "success",
        message:
          "Product is linked to existing order history and was deactivated cleanly instead of hard deletion.",
      };
    }

    revalidatePath("/admin/products");
    revalidatePath("/shop");
    return { status: "success", message: "Product deleted." };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminAddVariantAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const parsed = adminVariantSchema.safeParse({
      productId: String(formData.get("productId") ?? ""),
      sku: String(formData.get("sku") ?? ""),
      size: String(formData.get("size") ?? ""),
      color: String(formData.get("color") ?? ""),
      colorHex: String(formData.get("colorHex") ?? "#0B0908"),
      stock: formData.get("stock") ?? 0,
    });

    if (!parsed.success) {
      return {
        status: "error",
        message: "Fix highlighted variant fields.",
        fieldErrors: zodToFieldErrors(parsed.error),
      };
    }

    const supabaseAdmin = createSupabaseAdminClient();
    const { data: variant, error } = await supabaseAdmin
      .from("product_variants")
      .insert({
        product_id: parsed.data.productId,
        sku: parsed.data.sku,
        size: parsed.data.size,
        color: parsed.data.color,
        color_hex: parsed.data.colorHex || null,
        is_active: true,
      })
      .select("id")
      .single();

    if (error || !variant) {
      return {
        status: "error",
        message: error?.message ?? "Unable to create variant.",
      };
    }

    await supabaseAdmin.from("inventory").insert({
      variant_id: variant.id,
      quantity: parsed.data.stock,
      low_stock_threshold: 5,
    });

    revalidatePath("/admin/products");
    revalidatePath("/admin/inventory");
    return { status: "success", message: "Variant added to product." };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminUpsertCategoryAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const parsed = adminCategorySchema.safeParse({
      id: formData.get("id") ? String(formData.get("id")) : undefined,
      parentId: String(formData.get("parentId") ?? ""),
      name: String(formData.get("name") ?? ""),
      slug: String(formData.get("slug") ?? ""),
      subtitle: String(formData.get("subtitle") ?? ""),
      description: String(formData.get("description") ?? ""),
      imageUrl: String(formData.get("imageUrl") ?? "/images/categories/fashion.jpg"),
      sortOrder: formData.get("sortOrder") ?? 0,
      isActive: formData.get("isActive") === "on",
    });

    if (!parsed.success) {
      return {
        status: "error",
        message: "Fix highlighted category fields.",
        fieldErrors: zodToFieldErrors(parsed.error),
      };
    }

    const d = parsed.data;
    const supabaseAdmin = createSupabaseAdminClient();

    if (d.id) {
      const { error } = await supabaseAdmin
        .from("categories")
        .update({
          parent_id: d.parentId,
          name: d.name,
          slug: d.slug,
          subtitle: d.subtitle || null,
          description: d.description || null,
          image_url: d.imageUrl || null,
          sort_order: d.sortOrder,
          is_active: d.isActive,
        })
        .eq("id", d.id);
      if (error) return { status: "error", message: error.message };
    } else {
      const { error } = await supabaseAdmin.from("categories").insert({
        parent_id: d.parentId,
        name: d.name,
        slug: d.slug,
        subtitle: d.subtitle || null,
        description: d.description || null,
        image_url: d.imageUrl || null,
        sort_order: d.sortOrder,
        is_active: d.isActive,
        is_demo: false,
      });
      if (error) return { status: "error", message: error.message };
    }

    revalidatePath("/admin/categories");
    revalidatePath("/");
    revalidatePath("/shop");
    return {
      status: "success",
      message: d.id ? "Category updated." : "Category created.",
    };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminUpdateInventoryAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const parsed = adminInventoryUpdateSchema.safeParse({
      variantId: String(formData.get("variantId") ?? ""),
      quantity: formData.get("quantity"),
      lowStockThreshold: formData.get("lowStockThreshold") ?? 5,
    });

    if (!parsed.success) {
      return {
        status: "error",
        message: "Invalid stock quantity.",
        fieldErrors: zodToFieldErrors(parsed.error),
      };
    }

    const supabaseAdmin = createSupabaseAdminClient();
    const { error } = await supabaseAdmin
      .from("inventory")
      .update({
        quantity: parsed.data.quantity,
        low_stock_threshold: parsed.data.lowStockThreshold,
      })
      .eq("variant_id", parsed.data.variantId);

    if (error) return { status: "error", message: error.message };

    revalidatePath("/admin/inventory");
    revalidatePath("/admin");
    return { status: "success", message: "Inventory updated." };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminUpdateOrderStatusAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    const admin = await requireAdminUser();
    const parsed = adminOrderStatusUpdateSchema.safeParse({
      orderId: String(formData.get("orderId") ?? ""),
      newStatus: String(formData.get("newStatus") ?? ""),
      trackingNumber: String(formData.get("trackingNumber") ?? ""),
      trackingCarrier: String(formData.get("trackingCarrier") ?? ""),
      note: String(formData.get("note") ?? ""),
    });

    if (!parsed.success) {
      return {
        status: "error",
        message: "Invalid order status update payload.",
        fieldErrors: zodToFieldErrors(parsed.error),
      };
    }

    const d = parsed.data;
    const supabaseAdmin = createSupabaseAdminClient();
    const { data: current, error: fetchErr } = await supabaseAdmin
      .from("orders")
      .select("id, status, payment_status, delivered_at")
      .eq("id", d.orderId)
      .maybeSingle();

    if (fetchErr || !current) {
      return { status: "error", message: "Order not found." };
    }

    if (d.newStatus === "cancelled" || d.newStatus === "refunded" || d.newStatus === "returned") {
      await supabaseAdmin.rpc("restore_order_inventory_if_needed", {
        p_order_id: d.orderId,
      });
    }

    const updates: Record<string, unknown> = {
      status: d.newStatus,
      tracking_number: d.trackingNumber || null,
      tracking_carrier: d.trackingCarrier || null,
    };

    if (d.newStatus === "delivered" && !current.delivered_at) {
      updates.delivered_at = new Date().toISOString();
    }
    if (d.newStatus === "cancelled") {
      updates.cancelled_at = new Date().toISOString();
    }
    if (d.newStatus === "refunded") {
      updates.payment_status = "refunded";
    }

    const { error: updateErr } = await supabaseAdmin
      .from("orders")
      .update(updates)
      .eq("id", d.orderId);

    if (updateErr) return { status: "error", message: updateErr.message };

    await supabaseAdmin.from("order_status_history").insert({
      order_id: d.orderId,
      previous_status: current.status,
      new_status: d.newStatus,
      changed_by: admin.userId,
      actor_role: "admin",
      note:
        d.note ||
        `Status updated to ${d.newStatus.replace(/_/g, " ")} by ${admin.fullName}`,
    });

    revalidatePath("/admin/orders");
    revalidatePath(`/admin/orders/${d.orderId}`);
    revalidatePath(`/orders/${d.orderId}`);
    revalidatePath(`/orders/${d.orderId}/tracking`);
    revalidatePath("/admin");

    return { status: "success", message: "Order status logged & updated." };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminProcessCancelRequestAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    const admin = await requireAdminUser();
    const parsed = adminCancelDecisionSchema.safeParse({
      orderId: String(formData.get("orderId") ?? ""),
      decision: String(formData.get("decision") ?? ""),
      adminNote: String(formData.get("adminNote") ?? ""),
    });

    if (!parsed.success) {
      return { status: "error", message: "Invalid cancellation decision." };
    }

    const d = parsed.data;
    const supabaseAdmin = createSupabaseAdminClient();
    const { data: order } = await supabaseAdmin
      .from("orders")
      .select("id, status, payment_status, cancel_status")
      .eq("id", d.orderId)
      .maybeSingle();

    if (!order) return { status: "error", message: "Order not found." };

    if (d.decision === "approve") {
      await supabaseAdmin.rpc("restore_order_inventory_if_needed", {
        p_order_id: d.orderId,
      });

      const nextPaymentStatus =
        order.payment_status === "captured" ? "refunded" : order.payment_status;

      await supabaseAdmin
        .from("orders")
        .update({
          status: nextPaymentStatus === "refunded" ? "refunded" : "cancelled",
          payment_status: nextPaymentStatus,
          cancel_status: "approved",
          cancel_admin_note: d.adminNote || "Approved by administrator.",
          cancelled_at: new Date().toISOString(),
        })
        .eq("id", d.orderId);

      await supabaseAdmin.from("order_status_history").insert({
        order_id: d.orderId,
        previous_status: order.status,
        new_status: nextPaymentStatus === "refunded" ? "refunded" : "cancelled",
        changed_by: admin.userId,
        actor_role: "admin",
        note: `Cancellation approved${d.adminNote ? `: ${d.adminNote}` : ""}.`,
      });
    } else {
      await supabaseAdmin
        .from("orders")
        .update({
          cancel_status: "rejected",
          cancel_admin_note: d.adminNote || "Cancellation request declined.",
        })
        .eq("id", d.orderId);

      await supabaseAdmin.from("order_status_history").insert({
        order_id: d.orderId,
        previous_status: order.status,
        new_status: order.status,
        changed_by: admin.userId,
        actor_role: "admin",
        note: `Cancellation rejected${d.adminNote ? `: ${d.adminNote}` : ""}.`,
      });
    }

    revalidatePath("/admin/orders");
    revalidatePath(`/admin/orders/${d.orderId}`);
    revalidatePath(`/orders/${d.orderId}`);
    revalidatePath("/admin");

    return {
      status: "success",
      message:
        d.decision === "approve"
          ? "Cancellation approved and stock restored."
          : "Cancellation request rejected.",
    };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminProcessReturnAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    const admin = await requireAdminUser();
    const parsed = adminReturnDecisionSchema.safeParse({
      returnId: String(formData.get("returnId") ?? ""),
      orderId: String(formData.get("orderId") ?? ""),
      status: String(formData.get("status") ?? ""),
      refundAmount: formData.get("refundAmount"),
      adminNote: String(formData.get("adminNote") ?? ""),
    });

    if (!parsed.success) {
      return { status: "error", message: "Invalid return status payload." };
    }

    const d = parsed.data;
    const supabaseAdmin = createSupabaseAdminClient();

    const { data: order } = await supabaseAdmin
      .from("orders")
      .select("id, status")
      .eq("id", d.orderId)
      .maybeSingle();

    if (!order) return { status: "error", message: "Order not found." };

    const { error: retErr } = await supabaseAdmin
      .from("returns")
      .update({
        status: d.status,
        refund_amount: d.refundAmount,
        admin_note: d.adminNote || null,
      })
      .eq("id", d.returnId);

    if (retErr) return { status: "error", message: retErr.message };

    if (d.status === "picked_up") {
      await supabaseAdmin.rpc("restore_order_inventory_if_needed", {
        p_order_id: d.orderId,
      });
      await supabaseAdmin
        .from("orders")
        .update({ status: "returned" })
        .eq("id", d.orderId);
      await supabaseAdmin.from("order_status_history").insert({
        order_id: d.orderId,
        previous_status: order.status,
        new_status: "returned",
        changed_by: admin.userId,
        actor_role: "admin",
        note: `Return picked up & inventory restored${d.adminNote ? `: ${d.adminNote}` : ""}.`,
      });
    } else if (d.status === "refunded") {
      await supabaseAdmin.rpc("restore_order_inventory_if_needed", {
        p_order_id: d.orderId,
      });
      await supabaseAdmin
        .from("orders")
        .update({ status: "refunded", payment_status: "refunded" })
        .eq("id", d.orderId);
      await supabaseAdmin.from("order_status_history").insert({
        order_id: d.orderId,
        previous_status: order.status,
        new_status: "refunded",
        changed_by: admin.userId,
        actor_role: "admin",
        note: `Return refund issued${d.adminNote ? `: ${d.adminNote}` : ""}.`,
      });
    } else {
      await supabaseAdmin.from("order_status_history").insert({
        order_id: d.orderId,
        previous_status: order.status,
        new_status: order.status,
        changed_by: admin.userId,
        actor_role: "admin",
        note: `Return status changed to ${d.status}${d.adminNote ? `: ${d.adminNote}` : ""}.`,
      });
    }

    revalidatePath("/admin/orders");
    revalidatePath(`/admin/orders/${d.orderId}`);
    revalidatePath(`/orders/${d.orderId}`);
    revalidatePath("/admin");

    return { status: "success", message: `Return marked as ${d.status}.` };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminUpsertCouponAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const parsed = adminCouponSchema.safeParse({
      id: formData.get("id") ? String(formData.get("id")) : undefined,
      code: String(formData.get("code") ?? ""),
      description: String(formData.get("description") ?? ""),
      discountType: String(formData.get("discountType") ?? "percent"),
      discountValue: formData.get("discountValue"),
      minOrderAmount: formData.get("minOrderAmount") ?? 0,
      maxDiscountAmount: formData.get("maxDiscountAmount"),
      usageLimit: formData.get("usageLimit"),
      startsAt: String(formData.get("startsAt") ?? ""),
      expiresAt: String(formData.get("expiresAt") ?? ""),
      isActive: formData.get("isActive") === "on",
    });

    if (!parsed.success) {
      return {
        status: "error",
        message: "Fix highlighted coupon fields.",
        fieldErrors: zodToFieldErrors(parsed.error),
      };
    }

    const d = parsed.data;
    const supabaseAdmin = createSupabaseAdminClient();
    const payload = {
      code: d.code,
      description: d.description || null,
      discount_type: d.discountType,
      discount_value: d.discountValue,
      min_order_amount: d.minOrderAmount,
      max_discount_amount: d.maxDiscountAmount,
      usage_limit: d.usageLimit,
      starts_at: d.startsAt ? new Date(d.startsAt).toISOString() : null,
      expires_at: d.expiresAt ? new Date(d.expiresAt).toISOString() : null,
      is_active: d.isActive,
    };

    const { error } = d.id
      ? await supabaseAdmin.from("coupons").update(payload).eq("id", d.id)
      : await supabaseAdmin.from("coupons").insert(payload);

    if (error) return { status: "error", message: error.message };

    revalidatePath("/admin/coupons");
    return {
      status: "success",
      message: d.id ? "Coupon updated." : "Coupon created.",
    };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminToggleCouponAction(
  couponId: string,
  nextActive: boolean
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const supabaseAdmin = createSupabaseAdminClient();
    const { error } = await supabaseAdmin
      .from("coupons")
      .update({ is_active: nextActive })
      .eq("id", couponId);

    if (error) return { status: "error", message: error.message };
    revalidatePath("/admin/coupons");
    return {
      status: "success",
      message: nextActive ? "Coupon enabled." : "Coupon disabled.",
    };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminUpsertBannerAction(
  _prevState: FormActionState,
  formData: FormData
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const parsed = adminBannerSchema.safeParse({
      id: formData.get("id") ? String(formData.get("id")) : undefined,
      eyebrow: String(formData.get("eyebrow") ?? ""),
      title: String(formData.get("title") ?? ""),
      description: String(formData.get("description") ?? ""),
      ctaLabel: String(formData.get("ctaLabel") ?? ""),
      ctaHref: String(formData.get("ctaHref") ?? ""),
      imageUrl: String(formData.get("imageUrl") ?? ""),
      imageAlt: String(formData.get("imageAlt") ?? ""),
      theme: String(formData.get("theme") ?? "dark"),
      sortOrder: formData.get("sortOrder") ?? 0,
      isActive: formData.get("isActive") === "on",
      isDemo: formData.get("isDemo") === "on",
    });

    if (!parsed.success) {
      return {
        status: "error",
        message: "Fix highlighted banner fields.",
        fieldErrors: zodToFieldErrors(parsed.error),
      };
    }

    const d = parsed.data;
    const supabaseAdmin = createSupabaseAdminClient();
    const payload = {
      eyebrow: d.eyebrow,
      title: d.title,
      description: d.description,
      cta_label: d.ctaLabel,
      cta_href: d.ctaHref,
      image_url: d.imageUrl,
      image_alt: d.imageAlt,
      theme: d.theme,
      sort_order: d.sortOrder,
      is_active: d.isActive,
      is_demo: d.isDemo,
    };

    const { error } = d.id
      ? await supabaseAdmin
          .from("promotional_banners")
          .update(payload)
          .eq("id", d.id)
      : await supabaseAdmin.from("promotional_banners").insert(payload);

    if (error) return { status: "error", message: error.message };

    revalidatePath("/admin/banners");
    revalidatePath("/");
    return {
      status: "success",
      message: d.id ? "Promotional banner updated." : "Promotional banner created.",
    };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminToggleBannerAction(
  bannerId: string,
  nextActive: boolean
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const supabaseAdmin = createSupabaseAdminClient();
    const { error } = await supabaseAdmin
      .from("promotional_banners")
      .update({ is_active: nextActive })
      .eq("id", bannerId);

    if (error) return { status: "error", message: error.message };
    revalidatePath("/admin/banners");
    revalidatePath("/");
    return {
      status: "success",
      message: nextActive ? "Banner enabled." : "Banner disabled.",
    };
  } catch (err) {
    return handleAdminActionError(err);
  }
}

export async function adminDeleteBannerAction(
  bannerId: string
): Promise<FormActionState> {
  try {
    await requireAdminUser();
    const supabaseAdmin = createSupabaseAdminClient();
    const { error } = await supabaseAdmin
      .from("promotional_banners")
      .delete()
      .eq("id", bannerId);

    if (error) return { status: "error", message: error.message };
    revalidatePath("/admin/banners");
    revalidatePath("/");
    return { status: "success", message: "Banner deleted." };
  } catch (err) {
    return handleAdminActionError(err);
  }
}
