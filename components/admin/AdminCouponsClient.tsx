"use client";

import * as React from "react";
import { Edit3, Plus } from "lucide-react";
import {
  adminToggleCouponAction,
  adminUpsertCouponAction,
} from "@/app/actions/admin";
import { Badge, Button, Input, Select, useToast } from "@/components/ui";
import { formatINR } from "@/lib/format";
import type { FormActionState } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export interface AdminCouponRow {
  id: string;
  code: string;
  description: string;
  discountType: "percent" | "fixed";
  discountValue: number;
  minOrderAmount: number;
  maxDiscountAmount: number | null;
  usageLimit: number | null;
  usedCount: number;
  startsAt: string;
  expiresAt: string;
  isActive: boolean;
}

export function AdminCouponsClient({
  coupons,
}: {
  coupons: AdminCouponRow[];
}) {
  const { toast } = useToast();
  const [editing, setEditing] = React.useState<AdminCouponRow | null>(null);
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [state, action, isSaving] = React.useActionState(
    adminUpsertCouponAction,
    INITIAL_STATE
  );

  React.useEffect(() => {
    if (state.status === "success") {
      toast({ variant: "success", title: state.message });
    } else if (state.status === "error" && state.message) {
      toast({ variant: "error", title: state.message });
    }
  }, [state, toast]);

  const handleToggle = async (coupon: AdminCouponRow) => {
    setBusyId(coupon.id);
    const res = await adminToggleCouponAction(coupon.id, !coupon.isActive);
    setBusyId(null);
    toast({
      variant: res.status === "success" ? "info" : "error",
      title: res.message,
    });
  };

  return (
    <div className="flex flex-col gap-8">
      <form
        key={editing?.id ?? "new-coupon"}
        action={action}
        className="flex flex-col gap-4 rounded-card border border-beige bg-pure-white p-5 sm:p-6"
      >
        {editing && <input type="hidden" name="id" value={editing.id} />}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-beige pb-3">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            {editing ? `Edit Coupon: ${editing.code}` : "Create Coupon"}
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
            label="Coupon Code"
            name="code"
            required
            defaultValue={editing?.code ?? ""}
            placeholder="FESTIVE15"
            error={state.fieldErrors?.code}
          />
          <Select
            label="Discount Type"
            name="discountType"
            defaultValue={editing?.discountType ?? "percent"}
            options={[
              { label: "Percentage (%)", value: "percent" },
              { label: "Flat INR (₹)", value: "fixed" },
            ]}
          />
          <Input
            label="Discount Value"
            name="discountValue"
            type="number"
            step="0.01"
            required
            defaultValue={editing ? String(editing.discountValue) : ""}
            error={state.fieldErrors?.discountValue}
          />
          <Input
            label="Minimum Order (INR)"
            name="minOrderAmount"
            type="number"
            step="0.01"
            defaultValue={String(editing?.minOrderAmount ?? 0)}
          />
          <Input
            label="Max Discount Cap (Optional)"
            name="maxDiscountAmount"
            type="number"
            step="0.01"
            defaultValue={
              editing?.maxDiscountAmount !== null &&
              editing?.maxDiscountAmount !== undefined
                ? String(editing.maxDiscountAmount)
                : ""
            }
          />
          <Input
            label="Usage Limit (Optional)"
            name="usageLimit"
            type="number"
            defaultValue={
              editing?.usageLimit !== null && editing?.usageLimit !== undefined
                ? String(editing.usageLimit)
                : ""
            }
          />
          <Input
            label="Starts At (Optional)"
            name="startsAt"
            type="datetime-local"
            defaultValue={editing?.startsAt ? editing.startsAt.slice(0, 16) : ""}
          />
          <Input
            label="Expires At (Optional)"
            name="expiresAt"
            type="datetime-local"
            defaultValue={editing?.expiresAt ? editing.expiresAt.slice(0, 16) : ""}
          />
          <Input
            label="Description"
            name="description"
            defaultValue={editing?.description ?? ""}
            placeholder="15% off on orders above ₹4,999"
          />
        </div>

        <label className="flex cursor-pointer items-center gap-2 text-xs text-charcoal">
          <input
            type="checkbox"
            name="isActive"
            defaultChecked={editing ? editing.isActive : true}
            className="h-4 w-4 accent-charcoal"
          />
          <span>Active Coupon</span>
        </label>

        <div className="flex justify-end">
          <Button type="submit" variant="primary" isLoading={isSaving}>
            {editing ? "Save Coupon" : "Create Coupon"}
          </Button>
        </div>
      </form>

      <div className="overflow-x-auto rounded-card border border-beige bg-pure-white p-5">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-beige text-[11px] uppercase tracking-[0.08em] text-muted-brown">
            <tr>
              <th className="py-2 pr-3">Code</th>
              <th className="py-2 pr-3">Value</th>
              <th className="py-2 pr-3">Min Order</th>
              <th className="py-2 pr-3">Usage</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-beige/70">
            {coupons.map((c) => (
              <tr key={c.id}>
                <td className="py-3 pr-3 font-mono font-semibold text-charcoal">
                  {c.code}
                </td>
                <td className="py-3 pr-3 text-charcoal">
                  {c.discountType === "percent"
                    ? `${c.discountValue}%`
                    : formatINR(c.discountValue)}
                </td>
                <td className="py-3 pr-3 tabular-nums text-muted-brown">
                  {formatINR(c.minOrderAmount)}
                </td>
                <td className="py-3 pr-3 tabular-nums text-muted-brown">
                  {c.usedCount} / {c.usageLimit ?? "∞"}
                </td>
                <td className="py-3 pr-3">
                  <Badge
                    variant={c.isActive ? "success" : "error"}
                    size="sm"
                  >
                    {c.isActive ? "Active" : "Disabled"}
                  </Badge>
                </td>
                <td className="py-3">
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setEditing(c)}
                      leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                    >
                      Edit
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      isLoading={busyId === c.id}
                      onClick={() => void handleToggle(c)}
                    >
                      {c.isActive ? "Disable" : "Enable"}
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
