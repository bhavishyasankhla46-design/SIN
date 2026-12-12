"use client";

import * as React from "react";
import { adminUpdateInventoryAction } from "@/app/actions/admin";
import { Badge, Button, Input, useToast } from "@/components/ui";
import type { FormActionState } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export interface AdminInventoryRow {
  variantId: string;
  sku: string;
  productName: string;
  brand: string;
  size: string;
  color: string;
  quantity: number;
  lowStockThreshold: number;
}

function InventoryRowForm({ row }: { row: AdminInventoryRow }) {
  const { toast } = useToast();
  const [state, action, isSaving] = React.useActionState(
    adminUpdateInventoryAction,
    INITIAL_STATE
  );

  React.useEffect(() => {
    if (state.status === "success") {
      toast({
        variant: "success",
        title: `${row.sku} updated`,
        description: state.message,
      });
    } else if (state.status === "error" && state.message) {
      toast({ variant: "error", title: state.message });
    }
  }, [row.sku, state, toast]);

  const isOut = row.quantity === 0;
  const isLow = !isOut && row.quantity <= row.lowStockThreshold;

  return (
    <tr>
      <td className="py-3 pr-3 font-mono font-medium text-charcoal">
        {row.sku}
      </td>
      <td className="py-3 pr-3">
        <p className="font-medium text-charcoal">{row.productName}</p>
        <p className="text-[11px] text-muted-brown">
          {row.brand} · {row.size} · {row.color}
        </p>
      </td>
      <td className="py-3 pr-3">
        <Badge
          variant={isOut ? "error" : isLow ? "warning" : "success"}
          size="sm"
        >
          {isOut ? "Out of Stock" : isLow ? "Low Stock" : "In Stock"}
        </Badge>
      </td>
      <td className="py-3" colSpan={2}>
        <form
          action={action}
          className="flex flex-wrap items-center gap-2"
        >
          <input type="hidden" name="variantId" value={row.variantId} />
          <input
            aria-label={`Quantity for ${row.sku}`}
            name="quantity"
            type="number"
            min={0}
            defaultValue={row.quantity}
            className="h-9 w-24 rounded-editorial border border-beige bg-pure-white px-2.5 text-xs text-charcoal tabular-nums"
          />
          <input
            aria-label={`Threshold for ${row.sku}`}
            name="lowStockThreshold"
            type="number"
            min={0}
            defaultValue={row.lowStockThreshold}
            className="h-9 w-20 rounded-editorial border border-beige bg-pure-white px-2.5 text-xs text-charcoal tabular-nums"
          />
          <Button
            type="submit"
            variant="secondary"
            size="sm"
            isLoading={isSaving}
          >
            Update
          </Button>
        </form>
      </td>
    </tr>
  );
}

export function AdminInventoryClient({
  rows,
}: {
  rows: AdminInventoryRow[];
}) {
  const [query, setQuery] = React.useState("");

  const filtered = rows.filter((r) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      r.sku.toLowerCase().includes(q) ||
      r.productName.toLowerCase().includes(q) ||
      r.brand.toLowerCase().includes(q)
    );
  });

  return (
    <div className="rounded-card border border-beige bg-pure-white p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-2xl font-medium text-charcoal">
          Variant Stock Levels ({filtered.length})
        </h2>
        <div className="w-full sm:w-64">
          <Input
            aria-label="Filter SKU or product"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search SKU or product..."
          />
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-beige text-[11px] uppercase tracking-[0.08em] text-muted-brown">
            <tr>
              <th className="py-2 pr-3">SKU</th>
              <th className="py-2 pr-3">Product & Option</th>
              <th className="py-2 pr-3">State</th>
              <th className="py-2">Qty / Low Threshold</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-beige/70">
            {filtered.map((row) => (
              <InventoryRowForm key={row.variantId} row={row} />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
