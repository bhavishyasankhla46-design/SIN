"use client";

import * as React from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Info,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { ToastMessage, ToastVariant } from "@/types";

type ToastInput = Omit<ToastMessage, "id">;

interface ToastContextValue {
  toasts: ToastMessage[];
  toast: (input: ToastInput) => string;
  dismiss: (id: string) => void;
  clear: () => void;
}

const ToastContext = React.createContext<ToastContextValue | null>(null);

const VARIANT_STYLES: Record<
  ToastVariant,
  { container: string; icon: React.ReactNode }
> = {
  success: {
    container: "border-success/30 bg-pure-white text-charcoal",
    icon: <CheckCircle2 className="h-4 w-4 text-success shrink-0" />,
  },
  error: {
    container: "border-error/30 bg-pure-white text-charcoal",
    icon: <AlertCircle className="h-4 w-4 text-error shrink-0" />,
  },
  warning: {
    container: "border-warning/30 bg-pure-white text-charcoal",
    icon: <AlertTriangle className="h-4 w-4 text-warning shrink-0" />,
  },
  info: {
    container: "border-beige bg-pure-white text-charcoal",
    icon: <Info className="h-4 w-4 text-info shrink-0" />,
  },
};

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = React.useState<ToastMessage[]>([]);
  const timersRef = React.useRef<Map<string, ReturnType<typeof setTimeout>>>(
    new Map()
  );

  const dismiss = React.useCallback((id: string) => {
    const timer = timersRef.current.get(id);
    if (timer) {
      clearTimeout(timer);
      timersRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const clear = React.useCallback(() => {
    timersRef.current.forEach((timer) => clearTimeout(timer));
    timersRef.current.clear();
    setToasts([]);
  }, []);

  const toast = React.useCallback(
    (input: ToastInput) => {
      const id =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

      const durationMs = input.durationMs ?? 4000;
      const nextToast: ToastMessage = {
        id,
        variant: "info",
        ...input,
      };

      setToasts((prev) => [...prev.slice(-3), nextToast]);

      if (durationMs > 0) {
        const timer = setTimeout(() => {
          dismiss(id);
        }, durationMs);
        timersRef.current.set(id, timer);
      }

      return id;
    },
    [dismiss]
  );

  React.useEffect(() => {
    const timers = timersRef.current;
    return () => {
      timers.forEach((timer) => clearTimeout(timer));
      timers.clear();
    };
  }, []);

  const value = React.useMemo(
    () => ({ toasts, toast, dismiss, clear }),
    [toasts, toast, dismiss, clear]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-label="Notifications"
        className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-2.5 sm:bottom-6 sm:right-6"
      >
        {toasts.map((item) => {
          const variant = item.variant ?? "info";
          const style = VARIANT_STYLES[variant];
          return (
            <div
              key={item.id}
              role="status"
              className={cn(
                "pointer-events-auto flex items-start gap-3 rounded-card border p-4 shadow-elevated transition-all",
                style.container
              )}
            >
              <span className="mt-0.5">{style.icon}</span>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-charcoal">
                  {item.title}
                </p>
                {item.description && (
                  <p className="mt-0.5 text-xs text-muted-brown">
                    {item.description}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismiss(item.id)}
                aria-label="Dismiss notification"
                className="inline-flex h-6 w-6 shrink-0 cursor-pointer items-center justify-center rounded-subtle text-muted-brown transition-colors hover:bg-beige/40 hover:text-charcoal"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = React.useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return ctx;
}
