"use client";

import * as React from "react";
import { Edit3, Plus, Trash2 } from "lucide-react";
import {
  adminAddVariantAction,
  adminDeleteProductAction,
  adminUpsertProductAction,
} from "@/app/actions/admin";
import { Badge, Button, Input, Select, useToast } from "@/components/ui";
import { formatINR } from "@/lib/format";
import type { FormActionState } from "@/types";
import { AdminImageUploader } from "./AdminImageUploader";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export interface AdminCategoryOption {
  id: string;
  name: string;
  parentId: string | null;
}

export interface AdminProductRow {
  id: string;
  name: string;
  slug: string;
  brand: string;
  categoryId: string;
  subcategoryId: string | null;
  shortDescription: string;
  description: string;
  price: number;
  originalPrice: number | null;
  hsnCode: string | null;
  gstRatePercent: number;
  badge: string | null;
  collections: string[];
  isTrending: boolean;
  isActive: boolean;
  isDemo: boolean;
  imageUrl: string;
  imageAlt: string;
  variants: {
    id: string;
    sku: string;
    size: string;
    color: string;
    stock: number;
  }[];
}

export function AdminProductsClient({
  products,
  categories,
}: {
  products: AdminProductRow[];
  categories: AdminCategoryOption[];
}) {
  const { toast } = useToast();
  const [editing, setEditing] = React.useState<AdminProductRow | null>(null);
  const [imageUrl, setImageUrl] = React.useState("");
  const [searchQuery, setSearchQuery] = React.useState("");
  const [busyId, setBusyId] = React.useState<string | null>(null);

  const [saveState, saveAction, isSaving] = React.useActionState(
    adminUpsertProductAction,
    INITIAL_STATE
  );
  const [variantState, variantAction, isSavingVariant] = React.useActionState(
    adminAddVariantAction,
    INITIAL_STATE
  );

  React.useEffect(() => {
    if (saveState.status === "success") {
      toast({ variant: "success", title: saveState.message });
    } else if (saveState.status === "error" && saveState.message) {
      toast({ variant: "error", title: saveState.message });
    }
  }, [saveState, toast]);

  React.useEffect(() => {
    if (variantState.status === "success") {
      toast({ variant: "success", title: variantState.message });
    } else if (variantState.status === "error" && variantState.message) {
      toast({ variant: "error", title: variantState.message });
    }
  }, [variantState, toast]);

  const mainCategories = categories.filter((c) => !c.parentId);
  const subCategories = categories.filter((c) => Boolean(c.parentId));

  const filteredProducts = products.filter((p) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      p.name.toLowerCase().includes(q) ||
      p.brand.toLowerCase().includes(q) ||
      p.slug.toLowerCase().includes(q)
    );
  });

  const handleEditClick = (product: AdminProductRow) => {
    setEditing(product);
    setImageUrl(product.imageUrl);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleResetNew = () => {
    setEditing(null);
    setImageUrl("");
  };

  const handleDelete = async (id: string) => {
    setBusyId(id);
    const res = await adminDeleteProductAction(id);
    setBusyId(null);
    toast({
      variant: res.status === "success" ? "info" : "error",
      title: res.message,
    });
    if (editing?.id === id) handleResetNew();
  };

  return (
    <div className="flex flex-col gap-8">
      {/* Create / Edit Product Form */}
      <form
        key={editing?.id ?? "new-product"}
        action={saveAction}
        className="flex flex-col gap-5 rounded-card border border-beige bg-pure-white p-5 sm:p-6"
      >
        {editing && <input type="hidden" name="id" value={editing.id} />}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-beige pb-3">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            {editing ? `Edit: ${editing.name}` : "Add New Product"}
          </h2>
          {editing && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleResetNew}
              leftIcon={<Plus className="h-3.5 w-3.5" />}
            >
              Create New Instead
            </Button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Input
            label="Product Name"
            name="name"
            required
            defaultValue={editing?.name ?? ""}
            error={saveState.fieldErrors?.name}
          />
          <Input
            label="URL Slug"
            name="slug"
            required
            defaultValue={editing?.slug ?? ""}
            placeholder="cashmere-silk-trench"
            error={saveState.fieldErrors?.slug}
          />
          <Input
            label="Brand"
            name="brand"
            required
            defaultValue={editing?.brand ?? ""}
            error={saveState.fieldErrors?.brand}
          />

          <Select
            label="Main Category"
            name="categoryId"
            required
            defaultValue={editing?.categoryId ?? mainCategories[0]?.id ?? ""}
            options={mainCategories.map((c) => ({ label: c.name, value: c.id }))}
            error={saveState.fieldErrors?.categoryId}
          />
          <Select
            label="Subcategory (Optional)"
            name="subcategoryId"
            defaultValue={editing?.subcategoryId ?? ""}
            placeholder="None"
            options={subCategories.map((c) => ({ label: c.name, value: c.id }))}
          />
          <Input
            label="Badge (Optional)"
            name="badge"
            defaultValue={editing?.badge ?? ""}
            placeholder="New Arrival"
          />

          <Input
            label="Selling Price (INR)"
            name="price"
            type="number"
            step="0.01"
            required
            defaultValue={editing ? String(editing.price) : ""}
            error={saveState.fieldErrors?.price}
          />
          <Input
            label="Compare-At MRP (Optional)"
            name="originalPrice"
            type="number"
            step="0.01"
            defaultValue={
              editing?.originalPrice ? String(editing.originalPrice) : ""
            }
          />
          <div className="grid grid-cols-2 gap-2">
            <Input
              label="HSN Code"
              name="hsnCode"
              defaultValue={editing?.hsnCode ?? ""}
              placeholder="6202"
            />
            <Input
              label="GST %"
              name="gstRatePercent"
              type="number"
              step="0.01"
              defaultValue={String(editing?.gstRatePercent ?? 12)}
            />
          </div>
        </div>

        <Input
          label="Short Description"
          name="shortDescription"
          required
          defaultValue={editing?.shortDescription ?? ""}
          error={saveState.fieldErrors?.shortDescription}
        />

        <div>
          <label className="mb-1.5 block text-xs font-medium uppercase tracking-[0.08em] text-charcoal">
            Full Description
          </label>
          <textarea
            name="description"
            required
            rows={3}
            defaultValue={editing?.description ?? ""}
            className="w-full rounded-editorial border border-beige bg-pure-white px-3.5 py-2.5 text-sm text-charcoal focus:border-charcoal focus:outline-none"
          />
          {saveState.fieldErrors?.description && (
            <p className="mt-1 text-xs text-error">
              {saveState.fieldErrors.description}
            </p>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 rounded-editorial border border-beige bg-warm-white p-4 sm:grid-cols-2">
          <div className="flex flex-col gap-3">
            <Input
              label="Primary Image URL"
              name="imageUrl"
              required
              value={imageUrl}
              onChange={(e) => setImageUrl(e.target.value)}
              placeholder="/images/products/coat.jpg or Supabase Storage URL"
              error={saveState.fieldErrors?.imageUrl}
            />
            <AdminImageUploader folder="products" onUploaded={setImageUrl} />
          </div>
          <div className="flex flex-col gap-3">
            <Input
              label="Image Alt Text"
              name="imageAlt"
              required
              defaultValue={editing?.imageAlt ?? ""}
              error={saveState.fieldErrors?.imageAlt}
            />
            <Input
              label="Collections CSV"
              name="collectionsCsv"
              defaultValue={editing?.collections.join(", ") ?? "new_arrivals"}
              placeholder="new_arrivals, best_sellers, trending"
            />
          </div>
        </div>

        {!editing && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <Input label="Initial SKU" name="sku" placeholder="VLZ-NEW-001" />
            <Input label="Initial Size" name="size" defaultValue="Standard" />
            <Input label="Initial Color" name="color" defaultValue="Charcoal" />
            <Input
              label="Initial Stock"
              name="initialStock"
              type="number"
              defaultValue="15"
            />
          </div>
        )}

        <div className="flex flex-wrap items-center gap-6 text-xs text-charcoal">
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              name="isActive"
              defaultChecked={editing ? editing.isActive : true}
              className="h-4 w-4 accent-charcoal"
            />
            <span>Active on Storefront</span>
          </label>
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              name="isTrending"
              defaultChecked={editing?.isTrending ?? false}
              className="h-4 w-4 accent-charcoal"
            />
            <span>Trending Featured</span>
          </label>
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              name="isDemo"
              defaultChecked={editing?.isDemo ?? false}
              className="h-4 w-4 accent-charcoal"
            />
            <span>Label as Demo</span>
          </label>
        </div>

        <div className="flex justify-end">
          <Button type="submit" variant="primary" isLoading={isSaving}>
            {editing ? "Save Product Changes" : "Create Product"}
          </Button>
        </div>
      </form>

      {/* Add Variant Panel when Editing */}
      {editing && (
        <form
          action={variantAction}
          className="flex flex-col gap-4 rounded-card border border-beige bg-pure-white p-5 sm:p-6"
        >
          <input type="hidden" name="productId" value={editing.id} />
          <h3 className="font-display text-xl font-medium text-charcoal">
            Add Variant to {editing.name}
          </h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
            <Input label="SKU" name="sku" required placeholder="VLZ-VAR-M" />
            <Input label="Size" name="size" required placeholder="M" />
            <Input label="Color" name="color" required placeholder="Sand" />
            <Input label="Color Hex" name="colorHex" defaultValue="#D9D0C4" />
            <Input label="Stock" name="stock" type="number" defaultValue="10" />
          </div>
          <div className="flex justify-end">
            <Button
              type="submit"
              variant="secondary"
              size="sm"
              isLoading={isSavingVariant}
            >
              Add Variant
            </Button>
          </div>
        </form>
      )}

      {/* Existing Catalogue Table */}
      <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            All Products ({filteredProducts.length})
          </h2>
          <div className="w-full sm:w-64">
            <Input
              aria-label="Filter products"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search name, brand, slug..."
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-beige text-[11px] uppercase tracking-[0.08em] text-muted-brown">
              <tr>
                <th className="py-2 pr-3">Product</th>
                <th className="py-2 pr-3">Price</th>
                <th className="py-2 pr-3">Variants / Stock</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-beige/70">
              {filteredProducts.map((p) => {
                const totalStock = p.variants.reduce((s, v) => s + v.stock, 0);
                return (
                  <tr key={p.id}>
                    <td className="py-3 pr-3">
                      <p className="font-medium text-charcoal">{p.name}</p>
                      <p className="text-[11px] text-muted-brown">
                        {p.brand} · /{p.slug}
                      </p>
                    </td>
                    <td className="py-3 pr-3 font-medium text-charcoal tabular-nums">
                      {formatINR(p.price)}
                    </td>
                    <td className="py-3 pr-3 text-muted-brown">
                      {p.variants.length} variants · {totalStock} units
                    </td>
                    <td className="py-3 pr-3">
                      <div className="flex flex-wrap gap-1">
                        <Badge
                          variant={p.isActive ? "success" : "error"}
                          size="sm"
                        >
                          {p.isActive ? "Active" : "Inactive"}
                        </Badge>
                        {p.isDemo && (
                          <Badge variant="demo" size="sm">
                            Demo
                          </Badge>
                        )}
                      </div>
                    </td>
                    <td className="py-3">
                      <div className="flex items-center gap-2">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => handleEditClick(p)}
                          leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                        >
                          Edit
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          isLoading={busyId === p.id}
                          onClick={() => void handleDelete(p.id)}
                          aria-label={`Delete ${p.name}`}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-error" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
