"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Database, RefreshCw } from "lucide-react";
import { Badge, Button } from "@/components/ui";

export interface CatalogUnavailableStateProps {
  title?: string;
  message: string;
  missingVars?: string[];
  compact?: boolean;
}

export function CatalogUnavailableState({
  title = "Supabase Database Not Connected",
  message,
  missingVars = [
    "NEXT_PUBLIC_SUPABASE_URL",
    "NEXT_PUBLIC_SUPABASE_ANON_KEY",
  ],
  compact = false,
}: CatalogUnavailableStateProps) {
  const router = useRouter();

  return (
    <div
      role="alert"
      className={
        compact
          ? "rounded-card border border-beige bg-pure-white p-6"
          : "mx-auto my-10 max-w-2xl rounded-card border border-beige bg-pure-white p-8 sm:p-10"
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-full border border-beige bg-warm-white text-charcoal">
            <Database className="h-4 w-4" aria-hidden="true" />
          </div>
          <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
            Database Configuration Required
          </span>
        </div>
        <Badge variant="warning" size="sm">
          Not Connected
        </Badge>
      </div>

      <h2 className="mt-4 font-display text-2xl font-medium text-charcoal sm:text-3xl">
        {title}
      </h2>

      <p className="mt-2 text-sm leading-relaxed text-muted-brown">{message}</p>

      {missingVars.length > 0 && (
        <div className="mt-4 rounded-editorial border border-beige bg-warm-white p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-charcoal">
            Required Environment Variables (.env.local)
          </p>
          <ul className="mt-2 flex flex-wrap gap-2">
            {missingVars.map((envVar) => (
              <li
                key={envVar}
                className="rounded-subtle border border-beige bg-pure-white px-2.5 py-1 font-mono text-xs text-charcoal"
              >
                {envVar}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center gap-3">
        <Button
          variant="primary"
          size="sm"
          onClick={() => router.refresh()}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
        >
          Retry Connection
        </Button>
        <Link
          href="/support"
          className="inline-flex h-9 items-center justify-center rounded-editorial border border-beige px-4 text-xs font-medium uppercase tracking-[0.08em] text-charcoal hover:bg-beige/40"
        >
          View Setup Steps (docs/SUPABASE_SETUP.md)
        </Link>
      </div>
    </div>
  );
}
