"use client";

import * as React from "react";
import { AlertCircle, CheckCircle2, Mail, MessageSquare } from "lucide-react";
import { submitContactAction } from "@/app/actions/contact";
import { Button, Input } from "@/components/ui";
import { zodToFieldErrors } from "@/lib/validation/auth";
import { contactMessageSchema } from "@/lib/validation/contact";
import type { FormActionState } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export function ContactFormClient() {
  const formRef = React.useRef<HTMLFormElement>(null);
  const [clientErrors, setClientErrors] = React.useState<
    Record<string, string>
  >({});
  const [state, formAction, isPending] = React.useActionState(
    submitContactAction,
    INITIAL_STATE
  );

  React.useEffect(() => {
    if (state.status === "success") {
      formRef.current?.reset();
    }
  }, [state]);

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const fd = new FormData(event.currentTarget);
    const parsed = contactMessageSchema.safeParse({
      name: String(fd.get("name") ?? ""),
      email: String(fd.get("email") ?? ""),
      phone: String(fd.get("phone") ?? ""),
      subject: String(fd.get("subject") ?? ""),
      orderNumber: String(fd.get("orderNumber") ?? ""),
      message: String(fd.get("message") ?? ""),
    });

    if (!parsed.success) {
      event.preventDefault();
      setClientErrors(zodToFieldErrors(parsed.error));
      return;
    }
    setClientErrors({});
  };

  const mergedErrors = {
    ...(state.fieldErrors ?? {}),
    ...clientErrors,
  };

  return (
    <form
      ref={formRef}
      action={formAction}
      onSubmit={handleSubmit}
      className="flex flex-col gap-5 rounded-card border border-beige bg-pure-white p-6 sm:p-8"
      noValidate
    >
      <div className="border-b border-beige pb-4">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.12em] text-muted-brown">
          <MessageSquare className="h-4 w-4" aria-hidden="true" />
          <span>Send an Inquiry</span>
        </div>
        <h2 className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl">
          Concierge Support Desk
        </h2>
      </div>

      {state.status === "success" && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-editorial border border-success/40 bg-success-bg p-4 text-xs text-success"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{state.message}</span>
        </div>
      )}

      {state.status === "error" && state.message && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-editorial border border-error/40 bg-error-bg/50 p-4 text-xs text-error"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{state.message}</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input
          label="Full Name"
          name="name"
          required
          placeholder="Diya Kulkarni"
          error={mergedErrors.name}
        />
        <Input
          label="Email Address"
          name="email"
          type="email"
          required
          placeholder="diya@example.com"
          error={mergedErrors.email}
        />
        <Input
          label="Indian Mobile Number (Optional)"
          name="phone"
          type="tel"
          placeholder="9876543210"
          error={mergedErrors.phone}
        />
        <Input
          label="Order Number (Optional)"
          name="orderNumber"
          placeholder="VLZ-20261209-ABC123"
          error={mergedErrors.orderNumber}
        />
      </div>

      <Input
        label="Subject"
        name="subject"
        required
        placeholder="Sizing advice, order tracking, or product question"
        error={mergedErrors.subject}
      />

      <div className="flex flex-col gap-1.5">
        <label
          htmlFor="contact-message"
          className="text-xs font-medium uppercase tracking-[0.08em] text-charcoal"
        >
          Message <span className="text-error">*</span>
        </label>
        <textarea
          id="contact-message"
          name="message"
          required
          rows={5}
          placeholder="Share details of how we can help..."
          className="w-full rounded-editorial border border-beige bg-pure-white px-3.5 py-2.5 text-sm text-charcoal placeholder:text-muted-brown/70 focus:border-charcoal focus:outline-none focus:ring-1 focus:ring-charcoal"
        />
        {mergedErrors.message && (
          <p className="text-xs text-error">{mergedErrors.message}</p>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-beige pt-4">
        <p className="flex items-center gap-1.5 text-xs text-muted-brown">
          <Mail className="h-3.5 w-3.5" aria-hidden="true" />
          Stored securely in Postgres (admin-only access via RLS).
        </p>
        <Button type="submit" variant="primary" size="lg" isLoading={isPending}>
          Send Message
        </Button>
      </div>
    </form>
  );
}
