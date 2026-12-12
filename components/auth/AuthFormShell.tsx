import Link from "next/link";
import { VelzoraSymbol } from "@/components/layout";
import { Breadcrumbs } from "@/components/ui";
import { SITE_CONFIG } from "@/data/site";

export interface AuthFormShellProps {
  breadcrumbLabel: string;
  eyebrow: string;
  title: string;
  subtitle: string;
  children: React.ReactNode;
}

export function AuthFormShell({
  breadcrumbLabel,
  eyebrow,
  title,
  subtitle,
  children,
}: AuthFormShellProps) {
  return (
    <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col px-4 py-10 sm:px-6 lg:px-8 lg:py-14">
      <Breadcrumbs
        items={[{ label: "Home", href: "/" }, { label: breadcrumbLabel }]}
      />

      <div className="mx-auto mt-8 w-full max-w-md rounded-card border border-beige bg-pure-white p-6 shadow-soft sm:p-8">
        <div className="mb-6 flex flex-col items-start gap-3 border-b border-beige/70 pb-5">
          <Link href="/" aria-label="VELZORA home" className="text-charcoal">
            <VelzoraSymbol size={28} />
          </Link>
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              {eyebrow}
            </p>
            <h1 className="mt-1 font-display text-3xl font-medium text-charcoal sm:text-4xl">
              {title}
            </h1>
            <p className="mt-1.5 text-sm text-muted-brown">{subtitle}</p>
          </div>
        </div>

        {children}

        <p className="mt-6 border-t border-beige/70 pt-4 text-center text-[11px] uppercase tracking-[0.12em] text-muted-brown">
          {SITE_CONFIG.name} · {SITE_CONFIG.tagline}
        </p>
      </div>
    </main>
  );
}
