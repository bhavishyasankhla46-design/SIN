"use client";

import * as React from "react";
import Link from "next/link";
import { AlertCircle, CheckCircle2, Mail } from "lucide-react";
import { forgotPasswordAction } from "@/app/actions/auth";
import { Button, Input } from "@/components/ui";
import { forgotPasswordSchema, zodToFieldErrors } from "@/lib/validation/auth";
import type { FormActionState } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export function ForgotPasswordForm() {
  const [email, setEmail] = React.useState("");
  const [clientErrors, setClientErrors] = React.useState<
    Record<string, string>
  >({});

  const [state, formAction, isPending] = React.useActionState(
    forgotPasswordAction,
    INITIAL_STATE
  );

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const parsed = forgotPasswordSchema.safeParse({ email });
    if (!parsed.success) {
      event.preventDefault();
      setClientErrors(zodToFieldErrors(parsed.error));
      return;
    }
    setClientErrors({});
  };

  const errors = {
    ...(state.fieldErrors ?? {}),
    ...clientErrors,
  };

  return (
    <div className="flex flex-col gap-5">
      {state.status === "success" && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-editorial border border-success/30 bg-success-bg p-3.5 text-xs text-success"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{state.message}</span>
        </div>
      )}

      {state.status === "error" && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-editorial border border-error/30 bg-error-bg p-3.5 text-xs text-error"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{state.message}</span>
        </div>
      )}

      <form
        action={formAction}
        onSubmit={handleSubmit}
        noValidate
        className="flex flex-col gap-4"
      >
        <Input
          label="Email Address"
          name="email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => {
            setEmail(e.target.value);
            if (errors.email) setClientErrors((p) => ({ ...p, email: "" }));
          }}
          error={errors.email}
          placeholder="you@example.in"
          leftAdornment={<Mail className="h-4 w-4" />}
        />

        <Button type="submit" variant="primary" fullWidth isLoading={isPending}>
          Send Reset Link
        </Button>
      </form>

      <p className="text-center text-sm text-muted-brown">
        Remembered your password?{" "}
        <Link
          href="/auth/login"
          className="font-medium text-charcoal underline underline-offset-4"
        >
          Back to Sign In
        </Link>
      </p>
    </div>
  );
}
