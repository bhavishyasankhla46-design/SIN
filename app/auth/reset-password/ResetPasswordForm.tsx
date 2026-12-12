"use client";

import * as React from "react";
import Link from "next/link";
import { AlertCircle, CheckCircle2, Lock } from "lucide-react";
import { resetPasswordAction } from "@/app/actions/auth";
import { Button, Input } from "@/components/ui";
import { resetPasswordSchema, zodToFieldErrors } from "@/lib/validation/auth";
import type { FormActionState } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export function ResetPasswordForm() {
  const [password, setPassword] = React.useState("");
  const [confirmPassword, setConfirmPassword] = React.useState("");
  const [clientErrors, setClientErrors] = React.useState<
    Record<string, string>
  >({});

  const [state, formAction, isPending] = React.useActionState(
    resetPasswordAction,
    INITIAL_STATE
  );

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const parsed = resetPasswordSchema.safeParse({ password, confirmPassword });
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

  if (state.status === "success") {
    return (
      <div className="flex flex-col gap-5">
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-editorial border border-success/30 bg-success-bg p-3.5 text-xs text-success"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{state.message}</span>
        </div>

        <Link
          href="/account"
          className="inline-flex h-11 w-full items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90"
        >
          Continue to Account
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5">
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
          label="New Password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
            if (errors.password) {
              setClientErrors((p) => ({ ...p, password: "" }));
            }
          }}
          error={errors.password}
          placeholder="Minimum 8 chars (letters + numbers)"
          leftAdornment={<Lock className="h-4 w-4" />}
        />

        <Input
          label="Confirm New Password"
          name="confirmPassword"
          type="password"
          autoComplete="new-password"
          required
          value={confirmPassword}
          onChange={(e) => {
            setConfirmPassword(e.target.value);
            if (errors.confirmPassword) {
              setClientErrors((p) => ({ ...p, confirmPassword: "" }));
            }
          }}
          error={errors.confirmPassword}
          placeholder="Re-enter your new password"
          leftAdornment={<Lock className="h-4 w-4" />}
        />

        <Button type="submit" variant="primary" fullWidth isLoading={isPending}>
          Update Password
        </Button>
      </form>
    </div>
  );
}
