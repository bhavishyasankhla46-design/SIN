"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  error?: string;
  leftAdornment?: React.ReactNode;
  rightAdornment?: React.ReactNode;
  containerClassName?: string;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  (
    {
      label,
      helperText,
      error,
      leftAdornment,
      rightAdornment,
      containerClassName,
      className,
      id,
      required,
      disabled,
      ...props
    },
    ref
  ) => {
    const generatedId = React.useId();
    const inputId = id ?? generatedId;
    const errorId = `${inputId}-error`;
    const helperId = `${inputId}-helper`;

    const describedBy = error
      ? errorId
      : helperText
        ? helperId
        : undefined;

    return (
      <div className={cn("flex flex-col gap-1.5 w-full", containerClassName)}>
        {label && (
          <label
            htmlFor={inputId}
            className="text-xs font-medium uppercase tracking-[0.08em] text-charcoal"
          >
            {label}
            {required && (
              <span className="ml-1 text-error" aria-hidden="true">
                *
              </span>
            )}
          </label>
        )}

        <div className="relative flex items-center">
          {leftAdornment && (
            <span className="pointer-events-none absolute left-3.5 flex items-center text-muted-brown">
              {leftAdornment}
            </span>
          )}

          <input
            ref={ref}
            id={inputId}
            required={required}
            disabled={disabled}
            aria-invalid={Boolean(error) || undefined}
            aria-describedby={describedBy}
            className={cn(
              "h-11 w-full rounded-editorial border bg-pure-white px-3.5 text-sm text-charcoal placeholder:text-muted-brown/80 transition-colors",
              "focus:outline-none focus:ring-2 focus:ring-charcoal/20 focus:border-charcoal",
              "disabled:cursor-not-allowed disabled:bg-beige-soft/60 disabled:text-muted-brown",
              error
                ? "border-error focus:border-error focus:ring-error/20"
                : "border-beige hover:border-muted-brown",
              Boolean(leftAdornment) && "pl-10",
              Boolean(rightAdornment) && "pr-10",
              className
            )}
            {...props}
          />

          {rightAdornment && (
            <span className="absolute right-3.5 flex items-center text-muted-brown">
              {rightAdornment}
            </span>
          )}
        </div>

        {error ? (
          <p id={errorId} role="alert" className="text-xs text-error">
            {error}
          </p>
        ) : helperText ? (
          <p id={helperId} className="text-xs text-muted-brown">
            {helperText}
          </p>
        ) : null}
      </div>
    );
  }
);

Input.displayName = "Input";
