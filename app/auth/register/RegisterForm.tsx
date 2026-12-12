"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  Phone,
  User,
} from "lucide-react";
import { registerAction, resendVerificationAction } from "@/app/actions/auth";
import { Button, Input } from "@/components/ui";
import { registerSchema, zodToFieldErrors } from "@/lib/validation/auth";
import type { FormActionState } from "@/types";

const INITIAL_REG_STATE: FormActionState<{ email?: string }> = {
  status: "idle",
  message: "",
};

const INITIAL_RESEND_STATE: FormActionState = { status: "idle", message: "" };

export function RegisterForm() {
  const [fullName, setFullName] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [confirmPassword, setConfirmPassword] = React.useState("");
  const [showPassword, setShowPassword] = React.useState(false);
  const [clientErrors, setClientErrors] = React.useState<
    Record<string, string>
  >({});

  const [state, formAction, isPending] = React.useActionState(
    registerAction,
    INITIAL_REG_STATE
  );

  const [resendState, resendAction, isResending] = React.useActionState(
    resendVerificationAction,
    INITIAL_RESEND_STATE
  );

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const parsed = registerSchema.safeParse({
      fullName,
      email,
      phone,
      password,
      confirmPassword,
    });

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
          className="flex flex-col gap-2 rounded-editorial border border-success/30 bg-success-bg p-4 text-sm text-success"
        >
          <div className="flex items-center gap-2 font-semibold">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Verify Your Email Address</span>
          </div>
          <p className="text-xs leading-relaxed text-charcoal/85">
            {state.message}
          </p>
        </div>

        {resendState.status === "success" && (
          <p role="status" className="text-xs text-success">
            {resendState.message}
          </p>
        )}
        {resendState.status === "error" && (
          <p role="alert" className="text-xs text-error">
            {resendState.message}
          </p>
        )}

        <form action={resendAction} className="flex flex-col gap-2">
          <input type="hidden" name="email" value={state.data?.email ?? email} />
          <Button
            type="submit"
            variant="secondary"
            fullWidth
            isLoading={isResending}
          >
            Resend Verification Email
          </Button>
        </form>

        <Link
          href="/auth/login"
          className="inline-flex h-11 w-full items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90"
        >
          Go to Sign In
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
          label="Full Name"
          name="fullName"
          type="text"
          autoComplete="name"
          required
          value={fullName}
          onChange={(e) => {
            setFullName(e.target.value);
            if (errors.fullName) {
              setClientErrors((p) => ({ ...p, fullName: "" }));
            }
          }}
          error={errors.fullName}
          placeholder="Aarav Sharma"
          leftAdornment={<User className="h-4 w-4" />}
        />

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
          label="Mobile Number (India, Optional)"
          name="phone"
          type="tel"
          autoComplete="tel"
          value={phone}
          onChange={(e) => {
            setPhone(e.target.value);
            if (errors.phone) setClientErrors((p) => ({ ...p, phone: "" }));
          }}
          error={errors.phone}
          placeholder="9876543210"
          helperText="10-digit Indian mobile starting with 6–9."
          leftAdornment={<Phone className="h-4 w-4" />}
        />

        <Input
          label="Password"
          name="password"
          type={showPassword ? "text" : "password"}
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

        <Input
          label="Confirm Password"
          name="confirmPassword"
          type={showPassword ? "text" : "password"}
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
          placeholder="Re-enter your password"
          leftAdornment={<Lock className="h-4 w-4" />}
        />

        <Button type="submit" variant="primary" fullWidth isLoading={isPending}>
          Create Account
        </Button>
      </form>

      <p className="text-center text-sm text-muted-brown">
        Already have an account?{" "}
        <Link
          href="/auth/login"
          className="font-medium text-charcoal underline underline-offset-4"
        >
          Sign in
        </Link>
      </p>
    </div>
  );
}
