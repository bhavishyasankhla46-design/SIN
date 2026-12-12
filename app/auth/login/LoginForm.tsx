"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2, Eye, EyeOff, Lock, Mail } from "lucide-react";
import { loginAction, resendVerificationAction } from "@/app/actions/auth";
import { Button, Input } from "@/components/ui";
import { loginSchema, zodToFieldErrors } from "@/lib/validation/auth";
import type { FormActionState } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export function LoginForm() {
  const searchParams = useSearchParams();
  const nextPath = searchParams.get("next") ?? "/account";
  const urlError = searchParams.get("error") ?? "";

  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [showPassword, setShowPassword] = React.useState(false);
  const [clientErrors, setClientErrors] = React.useState<
    Record<string, string>
  >({});

  const [state, formAction, isPending] = React.useActionState(
    loginAction,
    INITIAL_STATE
  );

  const [resendState, resendAction, isResending] = React.useActionState(
    resendVerificationAction,
    INITIAL_STATE
  );

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const parsed = loginSchema.safeParse({ email, password });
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

  const bannerMessage =
    state.status === "error" ? state.message : urlError || "";

  const showResendOption =
    bannerMessage.toLowerCase().includes("confirm") ||
    bannerMessage.toLowerCase().includes("verified");

  return (
    <div className="flex flex-col gap-5">
      {bannerMessage && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-editorial border border-error/30 bg-error-bg p-3.5 text-xs text-error"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{bannerMessage}</span>
        </div>
      )}

      {resendState.status === "success" && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-editorial border border-success/30 bg-success-bg p-3.5 text-xs text-success"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{resendState.message}</span>
        </div>
      )}

      {resendState.status === "error" && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-editorial border border-error/30 bg-error-bg p-3.5 text-xs text-error"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{resendState.message}</span>
        </div>
      )}

      <form
        action={formAction}
        onSubmit={handleSubmit}
        noValidate
        className="flex flex-col gap-4"
      >
        <input type="hidden" name="next" value={nextPath} />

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

        <Input
          label="Password"
          name="password"
          type={showPassword ? "text" : "password"}
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
            if (errors.password) {
              setClientErrors((p) => ({ ...p, password: "" }));
            }
          }}
          error={errors.password}
          placeholder="Enter your password"
          leftAdornment={<Lock className="h-4 w-4" />}
          rightAdornment={
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              className="cursor-pointer text-muted-brown hover:text-charcoal"
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Eye className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          }
        />

        <div className="flex justify-end">
          <Link
            href="/auth/forgot-password"
            className="text-xs font-medium text-muted-brown underline-offset-4 hover:text-charcoal hover:underline"
          >
            Forgot password?
          </Link>
        </div>

        <Button type="submit" variant="primary" fullWidth isLoading={isPending}>
          Sign In
        </Button>
      </form>

      {showResendOption && (
        <form action={resendAction} className="text-center">
          <input type="hidden" name="email" value={email} />
          <Button
            type="submit"
            variant="ghost"
            size="sm"
            isLoading={isResending}
          >
            Resend Verification Email
          </Button>
        </form>
      )}

      <p className="text-center text-sm text-muted-brown">
        New to VELZORA?{" "}
        <Link
          href="/auth/register"
          className="font-medium text-charcoal underline underline-offset-4"
        >
          Create an account
        </Link>
      </p>
    </div>
  );
}
