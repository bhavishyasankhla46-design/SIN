"use client";

import * as React from "react";
import { MapPin, Truck } from "lucide-react";
import { Badge, Button } from "@/components/ui";
import {
  estimateDeliveryByPincode,
  type PincodeDeliveryEstimate,
} from "@/lib/catalog/delivery";

export function PincodeChecker({ itemPrice }: { itemPrice: number }) {
  const [pincode, setPincode] = React.useState("");
  const [error, setError] = React.useState("");
  const [estimate, setEstimate] =
    React.useState<PincodeDeliveryEstimate | null>(null);

  const handleCheck = (event: React.FormEvent) => {
    event.preventDefault();
    const cleaned = pincode.trim();
    if (!cleaned) {
      setError("Please enter a 6-digit Indian PIN code.");
      setEstimate(null);
      return;
    }

    const result = estimateDeliveryByPincode(cleaned, itemPrice);
    if (!result) {
      setError(
        "Enter a valid 6-digit Indian PIN code (e.g. 400001, 560001, 110001)."
      );
      setEstimate(null);
      return;
    }

    setError("");
    setEstimate(result);
  };

  return (
    <div className="rounded-card border border-beige bg-pure-white p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <MapPin className="h-4 w-4 text-charcoal" aria-hidden="true" />
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
            Delivery & Serviceability Check
          </p>
        </div>
        <Badge variant="demo" size="sm">
          Demo Rule
        </Badge>
      </div>

      <form onSubmit={handleCheck} noValidate className="mt-3 flex gap-2">
        <div className="flex-1 min-w-0">
          <label htmlFor="pdp-pincode-input" className="sr-only">
            6-digit Indian PIN code
          </label>
          <input
            id="pdp-pincode-input"
            type="text"
            inputMode="numeric"
            maxLength={6}
            value={pincode}
            onChange={(event) => {
              const digitsOnly = event.target.value.replace(/\D/g, "");
              setPincode(digitsOnly);
              if (error) setError("");
            }}
            placeholder="Enter 6-digit PIN (e.g. 400001)"
            aria-invalid={Boolean(error) || undefined}
            className="h-10 w-full rounded-editorial border border-beige bg-warm-white px-3 text-sm text-charcoal placeholder:text-muted-brown focus:border-charcoal focus:outline-none"
          />
        </div>
        <Button type="submit" variant="secondary" size="sm" className="h-10">
          Check
        </Button>
      </form>

      {error && (
        <p role="alert" className="mt-2 text-xs text-error">
          {error}
        </p>
      )}

      {estimate && (
        <div
          role="status"
          className="mt-3 flex flex-col gap-1 rounded-editorial border border-beige/80 bg-warm-white p-3 text-xs"
        >
          <div className="flex items-center gap-2 font-medium text-charcoal">
            <Truck className="h-3.5 w-3.5 text-success" aria-hidden="true" />
            <span>
              Estimated delivery to {estimate.pincode} in{" "}
              <strong>{estimate.estimatedDateRange}</strong>
            </span>
          </div>
          <p className="text-muted-brown">
            {estimate.zoneLabel} ·{" "}
            {estimate.freeShippingEligible
              ? "Complimentary shipping applied"
              : "Standard shipping ₹149 (free above ₹2,999)"}{" "}
            ·{" "}
            {estimate.codAvailable
              ? "Cash on Delivery eligible"
              : "Prepaid orders only"}
          </p>
        </div>
      )}
    </div>
  );
}
