"use client";

import * as React from "react";
import { Edit3, Plus } from "lucide-react";
import { adminUpsertCategoryAction } from "@/app/actions/admin";
import { Badge, Button, Input, Select, useToast } from "@/components/ui";
import type { FormActionState } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export interface AdminCategoryRow {
  id: string;
  parentId: string | null;
  name: string;
  slug: string;
  subtitle: string;
  description: string;
  imageUrl: string;
  sortOrder: number;
  isActive: boolean;
}

export function AdminCategoriesClient({
  categories,
}: {
  categories: AdminCategoryRow[];
}) {
  const { toast } = useToast();
  const [editing, setEditing] = React.useState<AdminCategoryRow | null>(null);
  const [state, action, isSaving] = React.useActionState(
    adminUpsertCategoryAction,
    INITIAL_STATE
  );

  React.useEffect(() => {
    if (state.status === "success") {
      toast({ variant: "success", title: state.message });
    } else if (state.status === "error" && state.message) {
      toast({ variant: "error", title: state.message });
    }
  }, [state, toast]);

  const parents = categories.filter((c) => !c.parentId);
  const parentNameMap = new Map(parents.map((p) => [p.id, p.name]));

  return (
    <div className="flex flex-col gap-8">
      <form
        key={editing?.id ?? "new-category"}
        action={action}
        className="flex flex-col gap-4 rounded-card border border-beige bg-pure-white p-5 sm:p-6"
      >
        {editing && <input type="hidden" name="id" value={editing.id} />}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-beige pb-3">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            {editing ? `Edit Category: ${editing.name}` : "Create Category"}
          </h2>
          {editing && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setEditing(null)}
              leftIcon={<Plus className="h-3.5 w-3.5" />}
            >
              Create New Instead
            </Button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Input
            label="Category Name"
            name="name"
            required
            defaultValue={editing?.name ?? ""}
            error={state.fieldErrors?.name}
          />
          <Input
            label="Slug"
            name="slug"
            required
            defaultValue={editing?.slug ?? ""}
            error={state.fieldErrors?.slug}
          />
          <Select
            label="Parent Category (Optional)"
            name="parentId"
            defaultValue={editing?.parentId ?? ""}
            placeholder="None (Top-Level Category)"
            options={parents
              .filter((p) => p.id !== editing?.id)
              .map((p) => ({ label: p.name, value: p.id }))}
          />
          <Input
            label="Subtitle"
            name="subtitle"
            defaultValue={editing?.subtitle ?? ""}
          />
          <Input
            label="Image URL"
            name="imageUrl"
            defaultValue={editing?.imageUrl ?? "/images/categories/fashion.jpg"}
          />
          <Input
            label="Sort Order"
            name="sortOrder"
            type="number"
            defaultValue={String(editing?.sortOrder ?? 10)}
          />
        </div>

        <Input
          label="Description"
          name="description"
          defaultValue={editing?.description ?? ""}
        />

        <label className="flex cursor-pointer items-center gap-2 text-xs text-charcoal">
          <input
            type="checkbox"
            name="isActive"
            defaultChecked={editing ? editing.isActive : true}
            className="h-4 w-4 accent-charcoal"
          />
          <span>Active in Storefront Navigation</span>
        </label>

        <div className="flex justify-end">
          <Button type="submit" variant="primary" isLoading={isSaving}>
            {editing ? "Update Category" : "Create Category"}
          </Button>
        </div>
      </form>

      <div className="overflow-x-auto rounded-card border border-beige bg-pure-white p-5">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-beige text-[11px] uppercase tracking-[0.08em] text-muted-brown">
            <tr>
              <th className="py-2 pr-3">Name</th>
              <th className="py-2 pr-3">Slug</th>
              <th className="py-2 pr-3">Level</th>
              <th className="py-2 pr-3">Order</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-beige/70">
            {categories.map((cat) => (
              <tr key={cat.id}>
                <td className="py-2.5 pr-3 font-medium text-charcoal">
                  {cat.name}
                </td>
                <td className="py-2.5 pr-3 font-mono text-muted-brown">
                  /{cat.slug}
                </td>
                <td className="py-2.5 pr-3 text-muted-brown">
                  {cat.parentId
                    ? `Sub of ${parentNameMap.get(cat.parentId) ?? "Parent"}`
                    : "Main Category"}
                </td>
                <td className="py-2.5 pr-3 tabular-nums">{cat.sortOrder}</td>
                <td className="py-2.5 pr-3">
                  <Badge
                    variant={cat.isActive ? "success" : "error"}
                    size="sm"
                  >
                    {cat.isActive ? "Active" : "Hidden"}
                  </Badge>
                </td>
                <td className="py-2.5">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setEditing(cat);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                    leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                  >
                    Edit
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
