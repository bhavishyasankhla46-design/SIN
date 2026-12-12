"use client";

import * as React from "react";
import { AlertCircle } from "lucide-react";
import { saveAddressAction } from "@/app/actions/account";
import { Button, Input, Modal, Select, useToast } from "@/components/ui";
import { INDIAN_STATE_SELECT_OPTIONS } from "@/lib/constants/india";
import { addressSchema, zodToFieldErrors } from "@/lib/validation/auth";
import type { FormActionState, UserAddress } from "@/types";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export interface AddressFormModalProps {
  open: boolean;
  onClose: () => void;
  editingAddress: UserAddress | null;
}

export function AddressFormModal({
  open,
  onClose,
  editingAddress,
}: AddressFormModalProps) {
  const formKey = editingAddress ? editingAddress.id : open ? "new-open" : "new-closed";

  return (
    <AddressFormModalInner
      key={formKey}
      open={open}
      onClose={onClose}
      editingAddress={editingAddress}
    />
  );
}

function AddressFormModalInner({
  open,
  onClose,
  editingAddress,
}: AddressFormModalProps) {
  const { toast } = useToast();

  const [label, setLabel] = React.useState(editingAddress?.label ?? "Home");
  const [fullName, setFullName] = React.useState(
    editingAddress?.fullName ?? ""
  );
  const [phone, setPhone] = React.useState(editingAddress?.phone ?? "");
  const [line1, setLine1] = React.useState(editingAddress?.line1 ?? "");
  const [line2, setLine2] = React.useState(editingAddress?.line2 ?? "");
  const [landmark, setLandmark] = React.useState(
    editingAddress?.landmark ?? ""
  );
  const [city, setCity] = React.useState(editingAddress?.city ?? "");
  const [stateValue, setStateValue] = React.useState(
    editingAddress?.state ?? ""
  );
  const [postalCode, setPostalCode] = React.useState(
    editingAddress?.postalCode ?? ""
  );
  const [gstin, setGstin] = React.useState(editingAddress?.gstin ?? "");
  const [isDefault, setIsDefault] = React.useState(
    editingAddress?.isDefault ?? false
  );
  const [clientErrors, setClientErrors] = React.useState<
    Record<string, string>
  >({});

  const [state, formAction, isPending] = React.useActionState(
    saveAddressAction,
    INITIAL_STATE
  );

  const lastHandledMsgRef = React.useRef("");
  React.useEffect(() => {
    if (
      state.status === "success" &&
      state.message &&
      lastHandledMsgRef.current !== state.message
    ) {
      lastHandledMsgRef.current = state.message;
      toast({ variant: "success", title: state.message });
      onClose();
    }
  }, [state.status, state.message, toast, onClose]);

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const parsed = addressSchema.safeParse({
      label,
      fullName,
      phone,
      line1,
      line2,
      landmark,
      city,
      state: stateValue,
      postalCode,
      gstin,
      isDefault,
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

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editingAddress ? "Edit Delivery Address" : "Add Delivery Address"}
      description="India delivery address with 6-digit PIN and state verification."
      size="lg"
    >
      <form
        action={formAction}
        onSubmit={handleSubmit}
        noValidate
        className="grid gap-4 sm:grid-cols-2"
      >
        {editingAddress && (
          <input type="hidden" name="addressId" value={editingAddress.id} />
        )}

        {state.status === "error" && (
          <div
            role="alert"
            className="sm:col-span-2 flex items-start gap-2 rounded-editorial border border-error/30 bg-error-bg p-3 text-xs text-error"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{state.message}</span>
          </div>
        )}

        <Input
          label="Address Label"
          name="label"
          required
          value={label}
          onChange={(e) => {
            setLabel(e.target.value);
            if (errors.label) setClientErrors((p) => ({ ...p, label: "" }));
          }}
          error={errors.label}
          placeholder="Home, Work, Studio..."
        />

        <Input
          label="Recipient Full Name"
          name="fullName"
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
        />

        <Input
          label="Mobile Number (India)"
          name="phone"
          type="tel"
          required
          value={phone}
          onChange={(e) => {
            setPhone(e.target.value);
            if (errors.phone) setClientErrors((p) => ({ ...p, phone: "" }));
          }}
          error={errors.phone}
          placeholder="9876543210"
          helperText="10-digit mobile starting with 6–9."
        />

        <Input
          label="PIN Code (6-Digit)"
          name="postalCode"
          inputMode="numeric"
          maxLength={6}
          required
          value={postalCode}
          onChange={(e) => {
            setPostalCode(e.target.value.replace(/\D/g, ""));
            if (errors.postalCode) {
              setClientErrors((p) => ({ ...p, postalCode: "" }));
            }
          }}
          error={errors.postalCode}
          placeholder="400001"
        />

        <div className="sm:col-span-2">
          <Input
            label="Address Line 1 (House / Building / Street)"
            name="line1"
            required
            value={line1}
            onChange={(e) => {
              setLine1(e.target.value);
              if (errors.line1) setClientErrors((p) => ({ ...p, line1: "" }));
            }}
            error={errors.line1}
            placeholder="Flat 402, Heritage Residency, Kala Ghoda"
          />
        </div>

        <Input
          label="Address Line 2 (Optional)"
          name="line2"
          value={line2}
          onChange={(e) => setLine2(e.target.value)}
          error={errors.line2}
          placeholder="Apartment, floor, or suite"
        />

        <Input
          label="Landmark (Optional)"
          name="landmark"
          value={landmark}
          onChange={(e) => setLandmark(e.target.value)}
          error={errors.landmark}
          placeholder="Near Horniman Circle"
        />

        <Input
          label="City / District"
          name="city"
          required
          value={city}
          onChange={(e) => {
            setCity(e.target.value);
            if (errors.city) setClientErrors((p) => ({ ...p, city: "" }));
          }}
          error={errors.city}
          placeholder="Mumbai"
        />

        <Select
          label="State / Union Territory"
          name="state"
          required
          value={stateValue}
          onChange={(e) => {
            setStateValue(e.target.value);
            if (errors.state) setClientErrors((p) => ({ ...p, state: "" }));
          }}
          placeholder="Select State or UT"
          options={INDIAN_STATE_SELECT_OPTIONS}
          error={errors.state}
        />

        <div className="sm:col-span-2">
          <Input
            label="GSTIN (Optional)"
            name="gstin"
            maxLength={15}
            value={gstin}
            onChange={(e) => {
              setGstin(e.target.value.toUpperCase());
              if (errors.gstin) setClientErrors((p) => ({ ...p, gstin: "" }));
            }}
            error={errors.gstin}
            placeholder="27AAAAA0000A1Z5"
            helperText="15-character GSTIN if billing to a registered Indian entity."
          />
        </div>

        <div className="sm:col-span-2">
          <label className="inline-flex cursor-pointer items-center gap-2.5 text-sm text-charcoal">
            <input
              type="checkbox"
              name="isDefault"
              checked={isDefault}
              onChange={(e) => setIsDefault(e.target.checked)}
              className="h-4 w-4 cursor-pointer accent-charcoal"
            />
            <span>Set as my default delivery address</span>
          </label>
        </div>

        <div className="sm:col-span-2 flex justify-end gap-3 border-t border-beige pt-4">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" isLoading={isPending}>
            {editingAddress ? "Save Changes" : "Add Address"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
