"use client";

import * as React from "react";
import { Printer, RotateCcw, XCircle } from "lucide-react";
import {
  requestOrderCancellationAction,
  requestOrderReturnAction,
} from "@/app/actions/orders";
import { Badge, Button, useToast } from "@/components/ui";
import { ORDER_POLICY_CONFIG } from "@/lib/config/commerce";
import {
  canRequestCancellation,
  canRequestReturn,
} from "@/lib/orders/lifecycle";
import type { FormActionState, OrderRecord } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export interface OrderActionsPanelProps {
  order: OrderRecord;
}

export function OrderActionsPanel({ order }: OrderActionsPanelProps) {
  const { toast } = useToast();
  const [showCancelForm, setShowCancelForm] = React.useState(false);
  const [showReturnForm, setShowReturnForm] = React.useState(false);

  const [cancelState, cancelAction, isSubmittingCancel] = React.useActionState(
    requestOrderCancellationAction,
    INITIAL_STATE
  );
  const [returnState, returnAction, isSubmittingReturn] = React.useActionState(
    requestOrderReturnAction,
    INITIAL_STATE
  );

  React.useEffect(() => {
    if (cancelState.status === "success") {
      toast({
        variant: "success",
        title: "Cancellation Submitted",
        description: cancelState.message,
      });
    } else if (cancelState.status === "error" && cancelState.message) {
      toast({
        variant: "error",
        title: "Cancellation Failed",
        description: cancelState.message,
      });
    }
  }, [cancelState, toast]);

  React.useEffect(() => {
    if (returnState.status === "success") {
      toast({
        variant: "success",
        title: "Return Submitted",
        description: returnState.message,
      });
    } else if (returnState.status === "error" && returnState.message) {
      toast({
        variant: "error",
        title: "Return Failed",
        description: returnState.message,
      });
    }
  }, [returnState, toast]);

  const cancelStatus = order.cancelStatus ?? "none";
  const cancelEligible = canRequestCancellation(order.status, cancelStatus);
  const returnEligibility = canRequestReturn(
    order.status,
    order.deliveredAt,
    order.returns ?? []
  );

  return (
    <div className="flex flex-col gap-4 rounded-card border border-beige bg-pure-white p-5 sm:p-6 print:hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-beige pb-3">
        <h2 className="font-display text-2xl font-medium text-charcoal">
          Order Actions & Requests
        </h2>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => window.print()}
          leftIcon={<Printer className="h-3.5 w-3.5" />}
        >
          Print GST Summary
        </Button>
      </div>

      {/* Cancellation Status / Form */}
      {cancelStatus !== "none" ? (
        <div className="rounded-editorial border border-beige bg-warm-white p-4 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold uppercase tracking-[0.08em] text-charcoal">
              Cancellation Request
            </span>
            <Badge
              variant={
                cancelStatus === "approved"
                  ? "success"
                  : cancelStatus === "rejected"
                    ? "error"
                    : "warning"
              }
              size="sm"
            >
              {cancelStatus}
            </Badge>
          </div>
          {order.cancelReason && (
            <p className="mt-1.5 text-muted-brown">
              Your reason: {order.cancelReason}
            </p>
          )}
          {order.cancelAdminNote && (
            <p className="mt-1 text-charcoal">
              Admin response: {order.cancelAdminNote}
            </p>
          )}
        </div>
      ) : cancelEligible ? (
        <div className="flex flex-col gap-3">
          {!showCancelForm ? (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-muted-brown">
                Need to cancel before dispatch? Submit a cancellation request.
              </p>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => setShowCancelForm(true)}
                leftIcon={<XCircle className="h-3.5 w-3.5" />}
              >
                Request Cancellation
              </Button>
            </div>
          ) : (
            <form
              action={cancelAction}
              className="flex flex-col gap-3 rounded-editorial border border-beige bg-warm-white p-4"
            >
              <input type="hidden" name="orderId" value={order.id} />
              <label className="text-xs font-semibold uppercase tracking-[0.08em] text-charcoal">
                Cancellation Reason (Required)
              </label>
              <textarea
                name="reason"
                required
                minLength={10}
                maxLength={500}
                rows={3}
                placeholder="Explain why you want to cancel this order (min 10 characters)..."
                className="w-full rounded-editorial border border-beige bg-pure-white px-3 py-2 text-sm text-charcoal focus:border-charcoal focus:outline-none"
              />
              {cancelState.fieldErrors?.reason && (
                <p className="text-xs text-error">
                  {cancelState.fieldErrors.reason}
                </p>
              )}
              <div className="flex flex-wrap justify-end gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setShowCancelForm(false)}
                >
                  Keep Order
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  isLoading={isSubmittingCancel}
                >
                  Submit Cancel Request
                </Button>
              </div>
            </form>
          )}
        </div>
      ) : (
        <p className="text-xs text-muted-brown">
          Cancellation window closed for orders in status “
          {order.status.replace(/_/g, " ")}”.
        </p>
      )}

      {/* Return Eligibility / Form */}
      <div className="border-t border-beige pt-4">
        {order.returns && order.returns.length > 0 ? (
          <div className="flex flex-col gap-2">
            {order.returns.map((ret) => (
              <div
                key={ret.id}
                className="rounded-editorial border border-beige bg-warm-white p-4 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold uppercase tracking-[0.08em] text-charcoal">
                    Return Request
                  </span>
                  <Badge
                    variant={
                      ret.status === "refunded" || ret.status === "approved"
                        ? "success"
                        : ret.status === "rejected"
                          ? "error"
                          : "warning"
                    }
                    size="sm"
                  >
                    {ret.status.replace(/_/g, " ")}
                  </Badge>
                </div>
                <p className="mt-1.5 text-muted-brown">Reason: {ret.reason}</p>
                {ret.adminNote && (
                  <p className="mt-1 text-charcoal">
                    Admin note: {ret.adminNote}
                  </p>
                )}
              </div>
            ))}
          </div>
        ) : returnEligibility.allowed ? (
          <div className="flex flex-col gap-3">
            {!showReturnForm ? (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-muted-brown">
                  Eligible within {ORDER_POLICY_CONFIG.returnWindowDays} days of
                  delivery (ends{" "}
                  {returnEligibility.windowEndsAt
                    ? new Date(returnEligibility.windowEndsAt).toLocaleDateString(
                        "en-IN"
                      )
                    : ""}
                  ).
                </p>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setShowReturnForm(true)}
                  leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                >
                  Request Return
                </Button>
              </div>
            ) : (
              <form
                action={returnAction}
                className="flex flex-col gap-3 rounded-editorial border border-beige bg-warm-white p-4"
              >
                <input type="hidden" name="orderId" value={order.id} />
                <label className="text-xs font-semibold uppercase tracking-[0.08em] text-charcoal">
                  Return Reason (Required)
                </label>
                <textarea
                  name="reason"
                  required
                  minLength={10}
                  maxLength={500}
                  rows={3}
                  placeholder="Size mismatch, defect, or wrong item received (min 10 characters)..."
                  className="w-full rounded-editorial border border-beige bg-pure-white px-3 py-2 text-sm text-charcoal focus:border-charcoal focus:outline-none"
                />
                {returnState.fieldErrors?.reason && (
                  <p className="text-xs text-error">
                    {returnState.fieldErrors.reason}
                  </p>
                )}
                <div className="flex flex-wrap justify-end gap-2">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setShowReturnForm(false)}
                  >
                    Cancel
                  </Button>
                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    isLoading={isSubmittingReturn}
                  >
                    Submit Return Request
                  </Button>
                </div>
              </form>
            )}
          </div>
        ) : (
          <p className="text-xs text-muted-brown">{returnEligibility.reason}</p>
        )}
      </div>
    </div>
  );
}
