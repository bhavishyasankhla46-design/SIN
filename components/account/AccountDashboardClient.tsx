"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Edit3,
  KeyRound,
  LogOut,
  MapPin,
  Package,
  Plus,
  Shield,
  Star,
  Trash2,
  User as UserIcon,
} from "lucide-react";
import {
  changePasswordAction,
  deleteAddressAction,
  setDefaultAddressAction,
  updateProfileAction,
} from "@/app/actions/account";
import { logoutAction } from "@/app/actions/auth";
import { Badge, Button, Input, useToast } from "@/components/ui";
import {
  changePasswordSchema,
  profileUpdateSchema,
  zodToFieldErrors,
} from "@/lib/validation/auth";
import type { FormActionState, UserAddress, UserProfile } from "@/types";
import { AddressFormModal } from "./AddressFormModal";

const INITIAL_STATE: FormActionState = { status: "idle", message: "" };

export interface AccountDashboardClientProps {
  profile: UserProfile;
  addresses: UserAddress[];
}

export function AccountDashboardClient({
  profile,
  addresses,
}: AccountDashboardClientProps) {
  const { toast } = useToast();

  // Profile form state
  const [fullName, setFullName] = React.useState(profile.fullName);
  const [phone, setPhone] = React.useState(profile.phone);
  const [profileErrors, setProfileErrors] = React.useState<
    Record<string, string>
  >({});
  const [profileState, profileAction, isSavingProfile] = React.useActionState(
    updateProfileAction,
    INITIAL_STATE
  );

  // Change password form state
  const [currentPassword, setCurrentPassword] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");
  const [confirmNewPassword, setConfirmNewPassword] = React.useState("");
  const [pwErrors, setPwErrors] = React.useState<Record<string, string>>({});
  const [pwState, pwAction, isChangingPw] = React.useActionState(
    changePasswordAction,
    INITIAL_STATE
  );

  // Address modal & busy states
  const [isAddressModalOpen, setIsAddressModalOpen] = React.useState(false);
  const [editingAddress, setEditingAddress] =
    React.useState<UserAddress | null>(null);
  const [busyAddressId, setBusyAddressId] = React.useState<string | null>(null);

  const handleProfileSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const parsed = profileUpdateSchema.safeParse({ fullName, phone });
    if (!parsed.success) {
      event.preventDefault();
      setProfileErrors(zodToFieldErrors(parsed.error));
      return;
    }
    setProfileErrors({});
  };

  const handlePwSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    const parsed = changePasswordSchema.safeParse({
      currentPassword,
      newPassword,
      confirmNewPassword,
    });
    if (!parsed.success) {
      event.preventDefault();
      setPwErrors(zodToFieldErrors(parsed.error));
      return;
    }
    setPwErrors({});
  };

  const lastPwSuccessRef = React.useRef("");
  React.useEffect(() => {
    if (
      pwState.status === "success" &&
      pwState.message &&
      lastPwSuccessRef.current !== pwState.message
    ) {
      lastPwSuccessRef.current = pwState.message;
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      toast({ variant: "success", title: pwState.message });
    }
  }, [pwState.status, pwState.message, toast]);

  const handleDeleteAddress = async (addressId: string) => {
    setBusyAddressId(addressId);
    const res = await deleteAddressAction(addressId);
    setBusyAddressId(null);
    toast({
      variant: res.status === "success" ? "info" : "error",
      title: res.message,
    });
  };

  const handleSetDefaultAddress = async (addressId: string) => {
    setBusyAddressId(addressId);
    const res = await setDefaultAddressAction(addressId);
    setBusyAddressId(null);
    toast({
      variant: res.status === "success" ? "success" : "error",
      title: res.message,
    });
  };

  const mergedProfileErrors = {
    ...(profileState.fieldErrors ?? {}),
    ...profileErrors,
  };
  const mergedPwErrors = {
    ...(pwState.fieldErrors ?? {}),
    ...pwErrors,
  };

  return (
    <div className="mt-8 flex flex-col gap-10">
      {/* Top Account Banner */}
      <div className="flex flex-col justify-between gap-5 rounded-card border border-beige bg-pure-white p-6 sm:flex-row sm:items-center sm:p-8">
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full border border-beige bg-charcoal text-warm-white">
            <UserIcon className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-display text-3xl font-medium text-charcoal">
                {profile.fullName || "VELZORA Member"}
              </h1>
              <Badge variant="beige" size="sm">
                {profile.role}
              </Badge>
              {profile.emailVerified ? (
                <Badge variant="success" size="sm">
                  Email Verified
                </Badge>
              ) : (
                <Badge variant="warning" size="sm">
                  Unverified Email
                </Badge>
              )}
            </div>
            <p className="mt-1 text-sm text-muted-brown">{profile.email}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Link
            href="/orders"
            className="inline-flex h-9 items-center gap-1.5 rounded-editorial border border-beige bg-pure-white px-4 text-xs font-medium uppercase tracking-[0.1em] text-charcoal hover:border-charcoal"
          >
            <Package className="h-3.5 w-3.5" aria-hidden="true" />
            My Orders
          </Link>
          {profile.role === "admin" && (
            <Link
              href="/admin"
              className="inline-flex h-9 items-center gap-1.5 rounded-editorial bg-charcoal px-4 text-xs font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90"
            >
              <Shield className="h-3.5 w-3.5" aria-hidden="true" />
              Admin
            </Link>
          )}
          <form action={logoutAction}>
            <Button
              type="submit"
              variant="secondary"
              size="sm"
              leftIcon={<LogOut className="h-3.5 w-3.5" />}
            >
              Sign Out
            </Button>
          </form>
        </div>
      </div>

      {/* Profile & Change Password Grid */}
      <div className="grid gap-8 lg:grid-cols-2">
        {/* Profile Form */}
        <section
          aria-labelledby="profile-settings-heading"
          className="rounded-card border border-beige bg-pure-white p-6 sm:p-7"
        >
          <div className="mb-5 border-b border-beige/70 pb-4">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
              Personal Details
            </p>
            <h2
              id="profile-settings-heading"
              className="mt-1 font-display text-2xl font-medium text-charcoal"
            >
              Account Settings
            </h2>
          </div>

          {profileState.status === "success" && (
            <div
              role="status"
              className="mb-4 flex items-center gap-2 rounded-editorial border border-success/30 bg-success-bg p-3 text-xs text-success"
            >
              <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{profileState.message}</span>
            </div>
          )}

          {profileState.status === "error" && (
            <div
              role="alert"
              className="mb-4 flex items-center gap-2 rounded-editorial border border-error/30 bg-error-bg p-3 text-xs text-error"
            >
              <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{profileState.message}</span>
            </div>
          )}

          <form
            action={profileAction}
            onSubmit={handleProfileSubmit}
            noValidate
            className="flex flex-col gap-4"
          >
            <Input
              label="Email Address"
              value={profile.email}
              disabled
              helperText="Primary account identifier."
            />

            <Input
              label="Full Name"
              name="fullName"
              required
              value={fullName}
              onChange={(e) => {
                setFullName(e.target.value);
                if (mergedProfileErrors.fullName) {
                  setProfileErrors((p) => ({ ...p, fullName: "" }));
                }
              }}
              error={mergedProfileErrors.fullName}
              placeholder="Aarav Sharma"
            />

            <Input
              label="Mobile Number (India)"
              name="phone"
              type="tel"
              value={phone}
              onChange={(e) => {
                setPhone(e.target.value);
                if (mergedProfileErrors.phone) {
                  setProfileErrors((p) => ({ ...p, phone: "" }));
                }
              }}
              error={mergedProfileErrors.phone}
              placeholder="9876543210"
              helperText="10-digit Indian mobile number (6–9 prefix)."
            />

            <div className="pt-2">
              <Button
                type="submit"
                variant="primary"
                isLoading={isSavingProfile}
              >
                Save Profile
              </Button>
            </div>
          </form>
        </section>

        {/* Password Update Form */}
        <section
          aria-labelledby="security-heading"
          className="rounded-card border border-beige bg-pure-white p-6 sm:p-7"
        >
          <div className="mb-5 flex items-start justify-between border-b border-beige/70 pb-4">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                Security
              </p>
              <h2
                id="security-heading"
                className="mt-1 font-display text-2xl font-medium text-charcoal"
              >
                Change Password
              </h2>
            </div>
            <KeyRound
              className="h-5 w-5 text-muted-brown"
              aria-hidden="true"
            />
          </div>

          {pwState.status === "error" && (
            <div
              role="alert"
              className="mb-4 flex items-center gap-2 rounded-editorial border border-error/30 bg-error-bg p-3 text-xs text-error"
            >
              <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{pwState.message}</span>
            </div>
          )}

          <form
            action={pwAction}
            onSubmit={handlePwSubmit}
            noValidate
            className="flex flex-col gap-4"
          >
            <Input
              label="Current Password"
              name="currentPassword"
              type="password"
              autoComplete="current-password"
              required
              value={currentPassword}
              onChange={(e) => {
                setCurrentPassword(e.target.value);
                if (mergedPwErrors.currentPassword) {
                  setPwErrors((p) => ({ ...p, currentPassword: "" }));
                }
              }}
              error={mergedPwErrors.currentPassword}
            />

            <Input
              label="New Password"
              name="newPassword"
              type="password"
              autoComplete="new-password"
              required
              value={newPassword}
              onChange={(e) => {
                setNewPassword(e.target.value);
                if (mergedPwErrors.newPassword) {
                  setPwErrors((p) => ({ ...p, newPassword: "" }));
                }
              }}
              error={mergedPwErrors.newPassword}
              helperText="At least 8 characters with letters and numbers."
            />

            <Input
              label="Confirm New Password"
              name="confirmNewPassword"
              type="password"
              autoComplete="new-password"
              required
              value={confirmNewPassword}
              onChange={(e) => {
                setConfirmNewPassword(e.target.value);
                if (mergedPwErrors.confirmNewPassword) {
                  setPwErrors((p) => ({ ...p, confirmNewPassword: "" }));
                }
              }}
              error={mergedPwErrors.confirmNewPassword}
            />

            <div className="pt-2">
              <Button
                type="submit"
                variant="secondary"
                isLoading={isChangingPw}
              >
                Update Password
              </Button>
            </div>
          </form>
        </section>
      </div>

      {/* Saved Addresses Section */}
      <section
        id="addresses"
        aria-labelledby="addresses-heading"
        className="rounded-card border border-beige bg-pure-white p-6 sm:p-8"
      >
        <div className="mb-6 flex flex-col gap-4 border-b border-beige/70 pb-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
              Delivery Book
            </p>
            <h2
              id="addresses-heading"
              className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl"
            >
              Saved Indian Addresses
            </h2>
          </div>

          <Button
            variant="primary"
            size="sm"
            onClick={() => {
              setEditingAddress(null);
              setIsAddressModalOpen(true);
            }}
            leftIcon={<Plus className="h-3.5 w-3.5" />}
          >
            Add New Address
          </Button>
        </div>

        {addresses.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-3 rounded-editorial border border-dashed border-beige bg-warm-white px-6 py-12 text-center">
            <MapPin className="h-6 w-6 text-muted-brown" aria-hidden="true" />
            <p className="font-display text-2xl text-charcoal">
              No saved addresses yet
            </p>
            <p className="max-w-md text-sm text-muted-brown">
              Add an Indian delivery address with your 6-digit PIN code for
              faster checkout.
            </p>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {addresses.map((addr) => {
              const isBusy = busyAddressId === addr.id;
              return (
                <article
                  key={addr.id}
                  className="flex flex-col justify-between gap-4 rounded-editorial border border-beige bg-warm-white p-5"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold uppercase tracking-[0.1em] text-charcoal">
                          {addr.label}
                        </span>
                        {addr.isDefault && (
                          <Badge variant="charcoal" size="sm">
                            Default
                          </Badge>
                        )}
                      </div>
                      <span className="font-mono text-xs text-muted-brown">
                        PIN {addr.postalCode}
                      </span>
                    </div>

                    <p className="mt-2 text-sm font-medium text-charcoal">
                      {addr.fullName}
                    </p>
                    <p className="mt-1 text-sm text-muted-brown">
                      {addr.line1}
                      {addr.line2 ? `, ${addr.line2}` : ""}
                      {addr.landmark ? ` (${addr.landmark})` : ""}
                    </p>
                    <p className="text-sm text-muted-brown">
                      {addr.city}, {addr.state} — {addr.postalCode}
                    </p>
                    <p className="mt-1 text-xs text-muted-brown">
                      Phone: +91 {addr.phone}
                      {addr.gstin ? ` · GSTIN: ${addr.gstin}` : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 border-t border-beige/70 pt-3">
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={isBusy}
                      onClick={() => {
                        setEditingAddress(addr);
                        setIsAddressModalOpen(true);
                      }}
                      leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                    >
                      Edit
                    </Button>

                    {!addr.isDefault && (
                      <Button
                        variant="ghost"
                        size="sm"
                        isLoading={isBusy}
                        onClick={() => handleSetDefaultAddress(addr.id)}
                        leftIcon={<Star className="h-3.5 w-3.5" />}
                      >
                        Set Default
                      </Button>
                    )}

                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={isBusy}
                      onClick={() => handleDeleteAddress(addr.id)}
                      leftIcon={<Trash2 className="h-3.5 w-3.5 text-error" />}
                      className="text-error hover:bg-error-bg/60"
                    >
                      Delete
                    </Button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <AddressFormModal
        open={isAddressModalOpen}
        onClose={() => setIsAddressModalOpen(false)}
        editingAddress={editingAddress}
      />
    </div>
  );
}
