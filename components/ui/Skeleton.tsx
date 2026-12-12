import * as React from "react";
import { cn } from "@/lib/utils";

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  rounded?: "none" | "subtle" | "editorial" | "card" | "pill";
}

const ROUNDED_CLASSES: Record<NonNullable<SkeletonProps["rounded"]>, string> = {
  none: "rounded-none",
  subtle: "rounded-subtle",
  editorial: "rounded-editorial",
  card: "rounded-card",
  pill: "rounded-pill",
};

export function Skeleton({
  rounded = "editorial",
  className,
  ...props
}: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "velzora-skeleton",
        ROUNDED_CLASSES[rounded],
        className
      )}
      {...props}
    />
  );
}

export interface SkeletonTextProps {
  lines?: number;
  className?: string;
}

export function SkeletonText({ lines = 3, className }: SkeletonTextProps) {
  return (
    <div className={cn("flex flex-col gap-2.5", className)} aria-hidden="true">
      {Array.from({ length: lines }, (_, index) => {
        const isLast = index === lines - 1 && lines > 1;
        return (
          <Skeleton
            key={index}
            className={cn("h-3.5", isLast ? "w-2/3" : "w-full")}
          />
        );
      })}
    </div>
  );
}

export function SkeletonProductCard({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "flex flex-col gap-3 rounded-card border border-beige/60 bg-pure-white p-3",
        className
      )}
    >
      <Skeleton className="aspect-[3/4] w-full" rounded="editorial" />
      <div className="flex flex-col gap-2 pt-1">
        <Skeleton className="h-3 w-1/3" />
        <Skeleton className="h-4 w-4/5" />
        <div className="flex items-center justify-between pt-1">
          <Skeleton className="h-4 w-24" />
          <Skeleton className="h-3.5 w-14" />
        </div>
      </div>
    </div>
  );
}
