import { AlertTriangle } from "lucide-react";

export function LegalTemplateNotice() {
  return (
    <div
      role="note"
      className="flex items-start gap-3 rounded-card border border-warning/40 bg-warning-bg p-4 text-xs leading-relaxed text-warning sm:p-5"
    >
      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      <div>
        <p className="font-semibold uppercase tracking-[0.08em]">
          Template Legal Notice — Counsel Review Required Before Launch
        </p>
        <p className="mt-1">
          This document contains placeholder template copy for preview and setup
          purposes only. It does not constitute legal, regulatory, or GST tax
          compliance advice. Have a qualified Indian legal professional and tax
          advisor review and customize every clause prior to going live.
        </p>
      </div>
    </div>
  );
}
