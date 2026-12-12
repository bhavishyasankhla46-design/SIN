import {
  CheckCircle2,
  Circle,
  Clock,
  RotateCcw,
  Truck,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui";
import {
  ORDER_FORWARD_TIMELINE,
  ORDER_TERMINAL_OUTCOMES,
  formatOrderStatusLabel,
} from "@/lib/orders/lifecycle";
import { cn } from "@/lib/utils";
import type { OrderHistoryEntry, OrderStatus } from "@/types";

export interface OrderStatusTimelineProps {
  currentStatus: OrderStatus;
  history?: OrderHistoryEntry[];
  trackingNumber?: string | null;
  trackingCarrier?: string | null;
}

export function OrderStatusTimeline({
  currentStatus,
  history = [],
  trackingNumber,
  trackingCarrier,
}: OrderStatusTimelineProps) {
  const isTerminalOutcome =
    currentStatus === "cancelled" ||
    currentStatus === "returned" ||
    currentStatus === "refunded";

  const currentForwardIdx = ORDER_FORWARD_TIMELINE.findIndex(
    (s) => s.key === currentStatus
  );

  // When order ended in Cancelled / Returned / Refunded, infer furthest reached forward step from history
  const furthestReachedIdx = isTerminalOutcome
    ? history.reduce((maxIdx, entry) => {
        const idx = ORDER_FORWARD_TIMELINE.findIndex(
          (s) => s.key === entry.newStatus || s.key === entry.previousStatus
        );
        return Math.max(maxIdx, idx);
      }, 0)
    : currentForwardIdx;

  return (
    <div className="flex flex-col gap-6">
      {(trackingNumber || trackingCarrier) && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-editorial border border-beige bg-warm-white px-4 py-3 text-xs">
          <div className="flex items-center gap-2 text-charcoal">
            <Truck className="h-4 w-4 text-muted-brown" aria-hidden="true" />
            <span>
              Carrier:{" "}
              <strong className="font-semibold">
                {trackingCarrier || "Assigned Courier"}
              </strong>
            </span>
          </div>
          {trackingNumber && (
            <span className="font-mono text-charcoal">
              Tracking ID: <strong>{trackingNumber}</strong>
            </span>
          )}
        </div>
      )}

      {/* Visual Step Progress */}
      <ol className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {ORDER_FORWARD_TIMELINE.map((stage, idx) => {
          const completed = furthestReachedIdx > idx;
          const active = !isTerminalOutcome && furthestReachedIdx === idx;
          return (
            <li
              key={stage.key}
              className={cn(
                "flex items-start gap-3 rounded-editorial border p-3.5 transition-colors",
                active
                  ? "border-charcoal bg-charcoal text-warm-white"
                  : completed
                    ? "border-charcoal/40 bg-pure-white text-charcoal"
                    : "border-beige bg-warm-white/60 text-muted-brown"
              )}
            >
              <div className="mt-0.5 shrink-0">
                {completed ? (
                  <CheckCircle2 className="h-4 w-4 text-success" aria-hidden="true" />
                ) : active ? (
                  <Clock className="h-4 w-4 text-warm-white" aria-hidden="true" />
                ) : (
                  <Circle className="h-4 w-4 opacity-50" aria-hidden="true" />
                )}
              </div>
              <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-[0.08em]">
                  {stage.label}
                </p>
                <p
                  className={cn(
                    "mt-1 text-[11px] leading-relaxed",
                    active ? "text-warm-white/85" : "text-muted-brown"
                  )}
                >
                  {stage.description}
                </p>
              </div>
            </li>
          );
        })}
      </ol>

      {/* Terminal Outcome Banner (Cancelled / Returned / Refunded) */}
      {isTerminalOutcome && (
        <div
          className={cn(
            "flex items-start gap-3 rounded-editorial border p-4 text-xs",
            currentStatus === "cancelled"
              ? "border-error/40 bg-error-bg/40 text-error"
              : "border-warning/40 bg-warning-bg text-warning"
          )}
        >
          {currentStatus === "cancelled" ? (
            <XCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <RotateCcw className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          <div>
            <p className="font-semibold uppercase tracking-[0.08em]">
              Current Stage: {ORDER_TERMINAL_OUTCOMES[currentStatus].label}
            </p>
            <p className="mt-0.5">
              {ORDER_TERMINAL_OUTCOMES[currentStatus].description}
            </p>
          </div>
        </div>
      )}

      {/* Chronological Audit Events */}
      <div className="border-t border-beige pt-4">
        <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-muted-brown">
          Status Activity Log
        </h3>
        {history.length === 0 ? (
          <p className="mt-2 text-xs text-muted-brown">
            Status initialized at order creation:{" "}
            <strong className="text-charcoal">
              {formatOrderStatusLabel(currentStatus)}
            </strong>
            .
          </p>
        ) : (
          <ul className="mt-3 space-y-3 border-l border-beige pl-4">
            {history.map((entry) => (
              <li key={entry.id} className="relative text-xs">
                <span
                  aria-hidden="true"
                  className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-charcoal"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline" size="sm">
                    {formatOrderStatusLabel(entry.newStatus as OrderStatus)}
                  </Badge>
                  <span className="text-[11px] uppercase tracking-[0.08em] text-muted-brown">
                    {entry.actorRole}
                  </span>
                  <time className="text-[11px] text-muted-brown">
                    {new Date(entry.createdAt).toLocaleString("en-IN", {
                      dateStyle: "medium",
                      timeStyle: "short",
                    })}
                  </time>
                </div>
                {entry.note && (
                  <p className="mt-1 text-charcoal/85">{entry.note}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
