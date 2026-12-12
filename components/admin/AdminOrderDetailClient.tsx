"use client";

import * as React from "react";
import {
  adminProcessCancelRequestAction,
  adminProcessReturnAction,
  adminUpdateOrderStatusAction,
} from "@/app/actions/admin";
import { Badge, Button, Input, Select, useToast } from "@/components/ui";
import { ALL_ORDER_STATUSES } from "@/lib/orders/lifecycle";
import type { FormActionState, OrderRecord } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export function AdminOrderDetailClient({ order }: { order: OrderRecord }) {
  const { toast } = useToast();

  const [statusState, statusAction, isSavingStatus] = React.useActionState(
    adminUpdateOrderStatusAction,
    INITIAL_STATE
  );
  const [cancelState, cancelAction, isSavingCancel] = React.useActionState(
    adminProcessCancelRequestAction,
    INITIAL_STATE
  );
  const [returnState, returnAction, isSavingReturn] = React.useActionState(
    adminProcessReturnAction,
    INITIAL_STATE
  );

  React.useEffect(() => {
    if (statusState.status === "success") {
      toast({ variant: "success", title: statusState.message });
    } else if (statusState.status === "error" && statusState.message) {
      toast({ variant: "error", title: statusState.message });
    }
  }, [statusState, toast]);

  React.useEffect(() => {
    if (cancelState.status === "success") {
      toast({ variant: "success", title: cancelState.message });
    } else if (cancelState.status === "error" && cancelState.message) {
      toast({ variant: "error", title: cancelState.message });
    }
  }, [cancelState, toast]);

  React.useEffect(() => {
    if (returnState.status === "success") {
      toast({ variant: "success", title: returnState.message });
    } else if (returnState.status === "error" && returnState.message) {
      toast({ variant: "error", title: returnState.message });
    }
  }, [returnState, toast]);

  return (
    <div className="flex flex-col gap-6">
      {/* Status Update & Tracking Form */}
      <form
        action={statusAction}
        className="flex flex-col gap-4 rounded-card border border-beige bg-pure-white p-5 sm:p-6"
      >
        <input type="hidden" name="orderId" value={order.id} />
        <h2 className="font-display text-2xl font-medium text-charcoal">
          Update Fulfillment Status & Tracking
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Select
            label="Order Status"
            name="newStatus"
            defaultValue={order.status}
            options={ALL_ORDER_STATUSES.map((s) => ({
              label: s.label,
              value: s.value,
            }))}
          />
          <Input
            label="Carrier Name"
            name="trackingCarrier"
            defaultValue={order.trackingCarrier ?? ""}
            placeholder="Delhivery / BlueDart"
          />
          <Input
            label="Tracking Number"
            name="trackingNumber"
            defaultValue={order.trackingNumber ?? ""}
            placeholder="AWB-123456789"
          />
        </div>
        <Input
          label="Status Change Audit Note"
          name="note"
          placeholder="Packed at Mumbai Hub and handed to courier."
        />
        <div className="flex justify-end">
          <Button type="submit" variant="primary" isLoading={isSavingStatus}>
            Save & Log Status Change
          </Button>
        </div>
      </form>

      {/* Pending Cancellation Decision */}
      {order.cancelStatus === "requested" && (
        <form
          action={cancelAction}
          className="flex flex-col gap-4 rounded-card border border-warning/40 bg-warning-bg/50 p-5 sm:p-6"
        >
          <input type="hidden" name="orderId" value={order.id} />
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-display text-2xl font-medium text-charcoal">
              Customer Cancellation Request
            </h2>
            <Badge variant="warning">Action Needed</Badge>
          </div>
          <p className="text-sm text-charcoal">
            Customer reason:{" "}
            <strong>{order.cancelReason || "Not provided"}</strong>
          </p>
          <Input
            label="Administrator Note"
            name="adminNote"
            placeholder="Optional decision note visible on customer order..."
          />
          <div className="flex flex-wrap justify-end gap-2.5">
            <Button
              type="submit"
              name="decision"
              value="reject"
              variant="secondary"
              isLoading={isSavingCancel}
            >
              Reject Request
            </Button>
            <Button
              type="submit"
              name="decision"
              value="approve"
              variant="primary"
              isLoading={isSavingCancel}
            >
              Approve Cancel & Restore Stock
            </Button>
          </div>
        </form>
      )}

      {/* Return Requests */}
      {order.returns && order.returns.length > 0 && (
        <div className="flex flex-col gap-4 rounded-card border border-beige bg-pure-white p-5 sm:p-6">
          <h2 className="font-display text-2xl font-medium text-charcoal">
            Return Requests ({order.returns.length})
          </h2>
          {order.returns.map((ret) => (
            <form
              key={ret.id}
              action={returnAction}
              className="flex flex-col gap-3 rounded-editorial border border-beige bg-warm-white p-4"
            >
              <input type="hidden" name="returnId" value={ret.id} />
              <input type="hidden" name="orderId" value={order.id} />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold uppercase tracking-[0.08em] text-charcoal">
                  Return ID · {ret.id.slice(0, 8)}
                </span>
                <Badge variant="outline" size="sm">
                  Current: {ret.status}
                </Badge>
              </div>
              <p className="text-xs text-muted-brown">
                Customer Reason: <strong className="text-charcoal">{ret.reason}</strong>
              </p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Select
                  label="Return Stage"
                  name="status"
                  defaultValue={ret.status === "requested" ? "approved" : ret.status}
                  options={[
                    { label: "Approved", value: "approved" },
                    { label: "Rejected", value: "rejected" },
                    { label: "Picked Up (Mark Returned)", value: "picked_up" },
                    { label: "Refunded (Restore Stock)", value: "refunded" },
                  ]}
                />
                <Input
                  label="Refund Amount (INR)"
                  name="refundAmount"
                  type="number"
                  step="0.01"
                  defaultValue={String(ret.refundAmount ?? order.totalAmount)}
                />
                <Input
                  label="Admin Note"
                  name="adminNote"
                  defaultValue={ret.adminNote ?? ""}
                  placeholder="Inspection / refund note"
                />
              </div>
              <div className="flex justify-end">
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  isLoading={isSavingReturn}
                >
                  Update Return Request
                </Button>
              </div>
            </form>
          ))}
        </div>
      )}
    </div>
  );
}
