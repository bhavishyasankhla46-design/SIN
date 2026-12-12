"use client";

import * as React from "react";
import { Edit3, Plus, Trash2 } from "lucide-react";
import {
  adminDeleteBannerAction,
  adminToggleBannerAction,
  adminUpsertBannerAction,
} from "@/app/actions/admin";
import { Badge, Button, Input, Select, useToast } from "@/components/ui";
import type { FormActionState, PromoBannerRecord } from "@/types";
import { AdminImageUploader } from "./AdminImageUploader";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export function AdminBannersClient({
  banners,
}: {
  banners: PromoBannerRecord[];
}) {
  const { toast } = useToast();
  const [editing, setEditing] = React.useState<PromoBannerRecord | null>(null);
  const [imageUrl, setImageUrl] = React.useState("");
  const [busyId, setBusyId] = React.useState<string | null>(null);

  const [state, action, isSaving] = React.useActionState(
    adminUpsertBannerAction,
    INITIAL_STATE
  );

  React.useEffect(() => {
    if (state.status === "success") {
      toast({ variant: "success", title: state.message });
    } else if (state.status === "error" && state.message) {
      toast({ variant: "error", title: state.message });
    }
  }, [state, toast]);

  const handleEdit = (banner: PromoBannerRecord) => {
    setEditing(banner);
    setImageUrl(banner.image);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleToggle = async (banner: PromoBannerRecord) => {
    setBusyId(banner.id);
    const res = await adminToggleBannerAction(banner.id, !banner.isActive);
    setBusyId(null);
    toast({
      variant: res.status === "success" ? "info" : "error",
      title: res.message,
    });
  };

  const handleDelete = async (id: string) => {
    setBusyId(id);
    const res = await adminDeleteBannerAction(id);
    setBusyId(null);
    toast({
      variant: res.status === "success" ? "info" : "error",
      title: res.message,
    });
    if (editing?.id === id) {
      setEditing(null);
      setImageUrl("");
    }
  };

  return (
    <div className="flex flex-col gap-8">
      <form
        key={editing?.id ?? "new-banner"}
        action={action}
        className="flex flex-col gap-4 rounded-card border border-beige bg-pure-white p-5 sm:p-6"
      >
        {editing && <input type="hidden" name="id" value={editing.id} />}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-beige pb-3">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            {editing
              ? `Edit Banner: ${editing.title}`
              : "Add Promotional Banner"}
          </h2>
          {editing && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                setEditing(null);
                setImageUrl("");
              }}
              leftIcon={<Plus className="h-3.5 w-3.5" />}
            >
              Create New Instead
            </Button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Input
            label="Eyebrow Label"
            name="eyebrow"
            required
            defaultValue={editing?.eyebrow ?? ""}
            placeholder="Demo Edit · Seasonal Capsule"
            error={state.fieldErrors?.eyebrow}
          />
          <Input
            label="Headline Title"
            name="title"
            required
            defaultValue={editing?.title ?? ""}
            error={state.fieldErrors?.title}
          />
          <Input
            label="CTA Button Label"
            name="ctaLabel"
            required
            defaultValue={editing?.ctaLabel ?? "Explore Now"}
            error={state.fieldErrors?.ctaLabel}
          />
          <Input
            label="CTA Target Path"
            name="ctaHref"
            required
            defaultValue={editing?.ctaHref ?? "/shop"}
            error={state.fieldErrors?.ctaHref}
          />
          <Select
            label="Card Theme"
            name="theme"
            defaultValue={editing?.theme ?? "dark"}
            options={[
              { label: "Dark Charcoal Surface", value: "dark" },
              { label: "Light Warm White Surface", value: "light" },
            ]}
          />
          <Input
            label="Sort Order"
            name="sortOrder"
            type="number"
            defaultValue={String(editing?.sortOrder ?? 1)}
          />
        </div>

        <Input
          label="Description"
          name="description"
          required
          defaultValue={editing?.description ?? ""}
          error={state.fieldErrors?.description}
        />

        <div className="grid grid-cols-1 gap-4 rounded-editorial border border-beige bg-warm-white p-4 sm:grid-cols-2">
          <div className="flex flex-col gap-3">
            <Input
              label="Banner Image URL"
              name="imageUrl"
              required
              value={imageUrl}
              onChange={(e) => setImageUrl(e.target.value)}
              error={state.fieldErrors?.imageUrl}
            />
            <AdminImageUploader folder="banners" onUploaded={setImageUrl} />
          </div>
          <Input
            label="Image Alt Text"
            name="imageAlt"
            required
            defaultValue={editing?.imageAlt ?? ""}
            error={state.fieldErrors?.imageAlt}
          />
        </div>

        <div className="flex flex-wrap gap-6 text-xs text-charcoal">
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              name="isActive"
              defaultChecked={editing ? editing.isActive : true}
              className="h-4 w-4 accent-charcoal"
            />
            <span>Active on Homepage</span>
          </label>
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              name="isDemo"
              defaultChecked={editing ? editing.isDemo : true}
              className="h-4 w-4 accent-charcoal"
            />
            <span>Demo Content</span>
          </label>
        </div>

        <div className="flex justify-end">
          <Button type="submit" variant="primary" isLoading={isSaving}>
            {editing ? "Save Banner" : "Create Banner"}
          </Button>
        </div>
      </form>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {banners.map((banner) => (
          <div
            key={banner.id}
            className="flex flex-col justify-between gap-4 rounded-card border border-beige bg-pure-white p-5"
          >
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-brown">
                  #{banner.sortOrder} · {banner.theme} theme
                </span>
                <div className="flex gap-1.5">
                  <Badge
                    variant={banner.isActive ? "success" : "error"}
                    size="sm"
                  >
                    {banner.isActive ? "Active" : "Hidden"}
                  </Badge>
                  {banner.isDemo && (
                    <Badge variant="demo" size="sm">
                      Demo
                    </Badge>
                  )}
                </div>
              </div>
              <h3 className="mt-2 font-display text-2xl font-medium text-charcoal">
                {banner.title}
              </h3>
              <p className="mt-1 text-xs text-muted-brown">
                {banner.description}
              </p>
              <p className="mt-2 font-mono text-[11px] text-charcoal">
                {banner.ctaLabel} &rarr; {banner.ctaHref}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 border-t border-beige pt-3">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => handleEdit(banner)}
                leftIcon={<Edit3 className="h-3.5 w-3.5" />}
              >
                Edit
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                isLoading={busyId === banner.id}
                onClick={() => void handleToggle(banner)}
              >
                {banner.isActive ? "Disable" : "Enable"}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                isLoading={busyId === banner.id}
                onClick={() => void handleDelete(banner.id)}
                aria-label={`Delete ${banner.title}`}
              >
                <Trash2 className="h-3.5 w-3.5 text-error" />
              </Button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
