"use client";

import * as React from "react";
import { ArrowRight, CheckCircle2, AlertCircle, Loader2 } from "lucide-react";
import { subscribeNewsletterAction } from "@/app/actions/newsletter";
import { useToast } from "@/components/ui";
import { cn } from "@/lib/utils";
import type { NewsletterActionState } from "@/types";

const INITIAL_STATE: NewsletterActionState = {
  status: "idle",
  message: "",
};

export interface NewsletterFormProps {
  tone?: "light" | "dark";
  idPrefix?: string;
  className?: string;
}

export function NewsletterForm({
  tone = "light",
  idPrefix = "newsletter",
  className,
}: NewsletterFormProps) {
  const { toast } = useToast();
  const [email, setEmail] = React.useState("");
  const [clientError, setClientError] = React.useState("");
  const [state, formAction, isPending] = React.useActionState(
    subscribeNewsletterAction,
    INITIAL_STATE
  );
  const lastAnnouncedRef = React.useRef<string>("");

  React.useEffect(() => {
    if (
      state.status === "success" &&
      state.message &&
      lastAnnouncedRef.current !== state.message
    ) {
      lastAnnouncedRef.current = state.message;
      toast({
        variant: "success",
        title: "Newsletter validated",
        description: state.message,
      });
    }
  }, [state.status, state.message, toast]);

  const inputId = `${idPrefix}-email`;
  const feedbackId = `${idPrefix}-feedback`;

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const trimmed = email.trim();
    if (!trimmed) {
      event.preventDefault();
      setClientError("Please enter your email address.");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      event.preventDefault();
      setClientError("Enter a valid email address (e.g. name@domain.in).");
      return;
    }
    setClientError("");
  };

  const activeError =
    clientError || (state.status === "error" ? state.message : "");
  const isDark = tone === "dark";

  return (
    <div className={cn("w-full", className)}>
      <form
        action={formAction}
        onSubmit={handleSubmit}
        noValidate
        className="flex flex-col gap-2.5 sm:flex-row sm:items-stretch"
      >
        <div className="flex-1 min-w-0">
          <label htmlFor={inputId} className="sr-only">
            Email address
          </label>
          <input
            id={inputId}
            name="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
              if (clientError) setClientError("");
            }}
            placeholder="Enter your email address"
            aria-invalid={Boolean(activeError) || undefined}
            aria-describedby={
              activeError || state.status === "success" ? feedbackId : undefined
            }
            disabled={isPending}
            className={cn(
              "h-11 w-full rounded-editorial border px-4 text-sm transition-colors focus:outline-none focus:ring-2",
              isDark
                ? "border-warm-white/25 bg-warm-white/5 text-warm-white placeholder:text-beige/65 focus:border-warm-white focus:ring-warm-white/20"
                : "border-beige bg-pure-white text-charcoal placeholder:text-muted-brown focus:border-charcoal focus:ring-charcoal/20",
              activeError &&
                (isDark ? "border-error/80" : "border-error focus:border-error")
            )}
          />
        </div>

        <button
          type="submit"
          disabled={isPending}
          className={cn(
            "inline-flex h-11 shrink-0 cursor-pointer items-center justify-center gap-2 rounded-editorial px-6 text-xs font-medium uppercase tracking-[0.1em] transition-colors disabled:opacity-50",
            isDark
              ? "bg-warm-white text-charcoal hover:bg-beige"
              : "bg-charcoal text-warm-white hover:bg-charcoal/90"
          )}
        >
          {isPending ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              <span>Submitting</span>
            </>
          ) : (
            <>
              <span>Subscribe</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </>
          )}
        </button>
      </form>

      {activeError ? (
        <p
          id={feedbackId}
          role="alert"
          className={cn(
            "mt-2 flex items-center gap-1.5 text-xs",
            isDark ? "text-[#F2A99F]" : "text-error"
          )}
        >
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{activeError}</span>
        </p>
      ) : state.status === "success" && state.message ? (
        <p
          id={feedbackId}
          role="status"
          className={cn(
            "mt-2 flex items-center gap-1.5 text-xs",
            isDark ? "text-[#B6D7C4]" : "text-success"
          )}
        >
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{state.message}</span>
        </p>
      ) : null}
    </div>
  );
}
