"use client";

import * as React from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Banknote,
  Building2,
  CheckCircle2,
  CreditCard,
  Lock,
  MapPin,
  ShieldCheck,
  ShoppingBag,
  Smartphone,
  Truck,
  UserCheck,
} from "lucide-react";
import { CartSummary, CouponForm } from "@/components/cart";
import { useStorefront } from "@/components/layout/StorefrontProvider";
import { Badge, Button, Input, Select, Skeleton, useToast } from "@/components/ui";
import {
  COD_CONFIG,
  SHIPPING_METHODS,
  calculateShippingFee,
} from "@/lib/config/commerce";
import { INDIAN_STATE_SELECT_OPTIONS } from "@/lib/constants/india";
import { formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";
import { zodToFieldErrors } from "@/lib/validation/auth";
import {
  checkoutAddressSchema,
  checkoutCustomerSchema,
} from "@/lib/validation/checkout";
import type {
  CheckoutConfigSnapshot,
  PaymentMethodSelection,
  RazorpayInstrumentHint,
  ServerCartQuote,
  ShippingMethodId,
  UserAddress,
} from "@/types";
import { CheckoutProgress } from "./CheckoutProgress";

const CHECKOUT_DRAFT_KEY = "velzora_checkout_draft_v1";

interface CustomerFormState {
  fullName: string;
  email: string;
  phone: string;
}

interface AddressFormState {
  fullName: string;
  phone: string;
  line1: string;
  line2: string;
  landmark: string;
  city: string;
  state: string;
  postalCode: string;
  gstin: string;
}

interface CheckoutDraft {
  customer: CustomerFormState;
  shippingAddress: AddressFormState;
  billingSameAsShipping: boolean;
  billingAddress: AddressFormState;
  shippingMethod: ShippingMethodId;
  paymentMethod: PaymentMethodSelection;
  instrumentHint: RazorpayInstrumentHint;
  notes: string;
}

const EMPTY_ADDRESS: AddressFormState = {
  fullName: "",
  phone: "",
  line1: "",
  line2: "",
  landmark: "",
  city: "",
  state: "",
  postalCode: "",
  gstin: "",
};

const DEFAULT_CONFIG: CheckoutConfigSnapshot = {
  supabaseConfigured: true,
  razorpayConfigured: false,
  testModeOnly: true,
  liveKeyBlocked: false,
  razorpayKeyId: null,
  missingRazorpayVars: [
    "NEXT_PUBLIC_RAZORPAY_KEY_ID",
    "RAZORPAY_KEY_SECRET",
    "RAZORPAY_WEBHOOK_SECRET",
  ],
  missingSupabaseVars: [],
  webhookConfigured: false,
  codEnabled: COD_CONFIG.enabled,
  codMaxOrderValue: COD_CONFIG.maxOrderValue,
  codInitialStatus: COD_CONFIG.initialOrderStatus,
};

interface RazorpayInstanceOptions {
  key: string;
  amount: number;
  currency: string;
  name: string;
  description: string;
  order_id: string;
  prefill?: {
    name?: string;
    email?: string;
    contact?: string;
    method?: string;
  };
  theme?: { color?: string };
  modal?: { ondismiss?: () => void };
  handler: (response: {
    razorpay_order_id: string;
    razorpay_payment_id: string;
    razorpay_signature: string;
  }) => void;
}

interface RazorpayWindowInstance {
  open: () => void;
  on: (
    event: string,
    handler: (payload: {
      error?: {
        description?: string;
        metadata?: { order_id?: string; payment_id?: string };
      };
    }) => void
  ) => void;
}

declare global {
  interface Window {
    Razorpay?: new (
      options: RazorpayInstanceOptions
    ) => RazorpayWindowInstance;
  }
}

function loadRazorpayScript(): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(false);
  if (window.Razorpay) return Promise.resolve(true);

  return new Promise((resolve) => {
    const existing = document.querySelector<HTMLScriptElement>(
      'script[src="https://checkout.razorpay.com/v1/checkout.js"]'
    );
    if (existing) {
      existing.addEventListener("load", () => resolve(Boolean(window.Razorpay)), {
        once: true,
      });
      existing.addEventListener("error", () => resolve(false), { once: true });
      return;
    }

    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.onload = () => resolve(Boolean(window.Razorpay));
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

function addressFromSaved(addr: UserAddress): AddressFormState {
  return {
    fullName: addr.fullName,
    phone: addr.phone,
    line1: addr.line1,
    line2: addr.line2 || "",
    landmark: addr.landmark || "",
    city: addr.city,
    state: addr.state,
    postalCode: addr.postalCode,
    gstin: addr.gstin || "",
  };
}

export function CheckoutClient() {
  const router = useRouter();
  const { toast } = useToast();
  const {
    quote: baseQuote,
    isSyncingCart,
    isAuthenticated,
    dbConfigured,
    appliedCouponCode,
    applyCoupon,
    removeCoupon,
    refreshCart,
  } = useStorefront();

  const [step, setStep] = React.useState<1 | 2 | 3 | 4 | 5>(1);
  const [maxReachedStep, setMaxReachedStep] = React.useState<number>(1);
  const [isBootstrapping, setIsBootstrapping] = React.useState(true);
  const [config, setConfig] = React.useState<CheckoutConfigSnapshot>(DEFAULT_CONFIG);
  const [savedAddresses, setSavedAddresses] = React.useState<UserAddress[]>([]);
  const [selectedAddressId, setSelectedAddressId] = React.useState<string>("custom");
  const [saveNewAddress, setSaveNewAddress] = React.useState(false);

  const [customer, setCustomer] = React.useState<CustomerFormState>({
    fullName: "",
    email: "",
    phone: "",
  });
  const [shippingAddress, setShippingAddress] =
    React.useState<AddressFormState>(EMPTY_ADDRESS);
  const [billingSameAsShipping, setBillingSameAsShipping] = React.useState(true);
  const [billingAddress, setBillingAddress] =
    React.useState<AddressFormState>(EMPTY_ADDRESS);
  const [shippingMethod, setShippingMethod] =
    React.useState<ShippingMethodId>("standard");
  const [paymentMethod, setPaymentMethod] =
    React.useState<PaymentMethodSelection>("razorpay");
  const [instrumentHint, setInstrumentHint] =
    React.useState<RazorpayInstrumentHint>("upi");
  const [notes, setNotes] = React.useState("");

  const [customerErrors, setCustomerErrors] = React.useState<
    Record<string, string>
  >({});
  const [addressErrors, setAddressErrors] = React.useState<
    Record<string, string>
  >({});
  const [billingErrors, setBillingErrors] = React.useState<
    Record<string, string>
  >({});
  const [submitError, setSubmitError] = React.useState("");
  const [isPlacingOrder, setIsPlacingOrder] = React.useState(false);

  // Load checkout config, user profile & saved addresses, and optional guest draft cleanly
  React.useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      let draft: Partial<CheckoutDraft> | null = null;
      try {
        const rawDraft = window.sessionStorage.getItem(CHECKOUT_DRAFT_KEY);
        if (rawDraft) draft = JSON.parse(rawDraft) as Partial<CheckoutDraft>;
      } catch {
        draft = null;
      }

      const [configRes, contextRes] = await Promise.all([
        fetch("/api/checkout/config", { cache: "no-store" }).catch(() => null),
        fetch("/api/checkout/context", { cache: "no-store" }).catch(() => null),
      ]);

      if (cancelled) return;

      let loadedConfig = DEFAULT_CONFIG;
      if (configRes && configRes.ok) {
        loadedConfig = (await configRes.json()) as CheckoutConfigSnapshot;
        setConfig(loadedConfig);
      }

      let profileData: CustomerFormState | null = null;
      let loadedAddresses: UserAddress[] = [];
      if (contextRes && contextRes.ok) {
        const ctxJson = (await contextRes.json()) as {
          authenticated?: boolean;
          profile?: CustomerFormState | null;
          addresses?: UserAddress[];
        };
        profileData = ctxJson.profile ?? null;
        loadedAddresses = ctxJson.addresses ?? [];
      }

      setSavedAddresses(loadedAddresses);

      if (draft?.customer) {
        setCustomer({
          fullName: draft.customer.fullName || profileData?.fullName || "",
          email: draft.customer.email || profileData?.email || "",
          phone: draft.customer.phone || profileData?.phone || "",
        });
      } else if (profileData) {
        setCustomer({
          fullName: profileData.fullName || "",
          email: profileData.email || "",
          phone: profileData.phone || "",
        });
      }

      if (draft?.shippingAddress?.line1) {
        setShippingAddress(draft.shippingAddress);
      } else if (loadedAddresses.length > 0) {
        const defaultAddr =
          loadedAddresses.find((a) => a.isDefault) ?? loadedAddresses[0];
        setSelectedAddressId(defaultAddr.id);
        setShippingAddress(addressFromSaved(defaultAddr));
      }

      if (draft?.billingAddress) {
        setBillingAddress(draft.billingAddress);
      }
      if (typeof draft?.billingSameAsShipping === "boolean") {
        setBillingSameAsShipping(draft.billingSameAsShipping);
      }
      if (draft?.shippingMethod) {
        setShippingMethod(draft.shippingMethod);
      }
      if (draft?.paymentMethod) {
        setPaymentMethod(draft.paymentMethod);
      } else if (!loadedConfig.razorpayConfigured && loadedConfig.codEnabled) {
        setPaymentMethod("cod");
      }
      if (draft?.instrumentHint) {
        setInstrumentHint(draft.instrumentHint);
      }
      if (draft?.notes) {
        setNotes(draft.notes);
      }

      setIsBootstrapping(false);
    }

    bootstrap();

    return () => {
      cancelled = true;
    };
  }, [isAuthenticated]);

  // Persist checkout form draft in sessionStorage so login redirect keeps fields intact
  React.useEffect(() => {
    if (isBootstrapping) return;
    try {
      const draft: CheckoutDraft = {
        customer,
        shippingAddress,
        billingSameAsShipping,
        billingAddress,
        shippingMethod,
        paymentMethod,
        instrumentHint,
        notes,
      };
      window.sessionStorage.setItem(CHECKOUT_DRAFT_KEY, JSON.stringify(draft));
    } catch {
      // Ignore storage errors
    }
  }, [
    isBootstrapping,
    customer,
    shippingAddress,
    billingSameAsShipping,
    billingAddress,
    shippingMethod,
    paymentMethod,
    instrumentHint,
    notes,
  ]);

  // Compute shipping-adjusted display quote matching server formula
  const displayQuote = React.useMemo<ServerCartQuote>(() => {
    const netMerchandise = Math.max(
      0,
      baseQuote.subtotal - baseQuote.discountAmount
    );
    const calculatedShipping = calculateShippingFee(
      netMerchandise,
      shippingMethod
    );
    const amountToFreeShipping =
      shippingMethod === "standard" &&
      netMerchandise > 0 &&
      netMerchandise < baseQuote.freeShippingThreshold
        ? baseQuote.freeShippingThreshold - netMerchandise
        : 0;

    return {
      ...baseQuote,
      shippingAmount: calculatedShipping,
      amountToFreeShipping,
      total: Math.max(0, netMerchandise + calculatedShipping),
    };
  }, [baseQuote, shippingMethod]);

  const codOverLimit =
    config.codMaxOrderValue !== null &&
    displayQuote.total > config.codMaxOrderValue;
  const isCodAvailable = config.codEnabled && !codOverLimit;

  const advanceToStep = (nextStep: 1 | 2 | 3 | 4 | 5) => {
    setSubmitError("");
    setStep(nextStep);
    setMaxReachedStep((prev) => Math.max(prev, nextStep));
  };

  const handleStep1Next = (e: React.FormEvent) => {
    e.preventDefault();
    const parsed = checkoutCustomerSchema.safeParse(customer);
    if (!parsed.success) {
      setCustomerErrors(zodToFieldErrors(parsed.error));
      return;
    }
    setCustomerErrors({});
    setCustomer(parsed.data);

    // Pre-fill shipping recipient from Step 1 if still empty
    setShippingAddress((prev) => ({
      ...prev,
      fullName: prev.fullName || parsed.data.fullName,
      phone: prev.phone || parsed.data.phone,
    }));
    advanceToStep(2);
  };

  const handleStep2Next = (e: React.FormEvent) => {
    e.preventDefault();
    const parsedShip = checkoutAddressSchema.safeParse(shippingAddress);
    const shipErrs = parsedShip.success
      ? {}
      : zodToFieldErrors(parsedShip.error);
    setAddressErrors(shipErrs);

    let billErrs: Record<string, string> = {};
    if (!billingSameAsShipping) {
      const parsedBill = checkoutAddressSchema.safeParse(billingAddress);
      if (!parsedBill.success) {
        billErrs = zodToFieldErrors(parsedBill.error);
      } else {
        setBillingAddress(parsedBill.data);
      }
    }
    setBillingErrors(billErrs);

    if (!parsedShip.success || Object.keys(billErrs).length > 0) {
      return;
    }
    setShippingAddress(parsedShip.data);
    advanceToStep(3);
  };

  const handleSelectSavedAddress = (address: UserAddress) => {
    setSelectedAddressId(address.id);
    setShippingAddress(addressFromSaved(address));
    setAddressErrors({});
    setSaveNewAddress(false);
  };

  const handlePlaceOrder = async () => {
    setSubmitError("");

    if (!config.supabaseConfigured || !dbConfigured) {
      setSubmitError(
        "Supabase is not configured. Configure .env.local before placing an order."
      );
      return;
    }

    if (!isAuthenticated) {
      setSubmitError(
        "Please sign in or create an account first so your order can be securely recorded."
      );
      return;
    }

    if (displayQuote.hasBlockingIssues || displayQuote.payableItemCount === 0) {
      setSubmitError(
        "Review out-of-stock or unavailable items in your bag before placing an order."
      );
      return;
    }

    if (paymentMethod === "cod" && !isCodAvailable) {
      setSubmitError("Cash on Delivery is unavailable for this order total.");
      return;
    }

    if (
      paymentMethod === "razorpay" &&
      (!config.razorpayConfigured || config.liveKeyBlocked)
    ) {
      setSubmitError(
        config.liveKeyBlocked
          ? "Live Razorpay keys are blocked. Configure Test Mode keys (rzp_test_*) only."
          : "Razorpay test payments are not configured yet."
      );
      return;
    }

    setIsPlacingOrder(true);

    try {
      const createRes = await fetch("/api/checkout/create-order", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer,
          shippingAddress,
          billingSameAsShipping,
          billingAddress: billingSameAsShipping ? undefined : billingAddress,
          shippingMethod,
          paymentMethod,
          instrumentHint,
          couponCode: appliedCouponCode || null,
          notes,
          saveAddress: saveNewAddress && selectedAddressId === "custom",
        }),
      });

      const createJson = (await createRes.json()) as {
        ok?: boolean;
        error?: string;
        paymentMethod?: "cod" | "razorpay";
        order?: {
          id: string;
          orderNumber: string;
          totalAmount: number;
        };
        razorpay?: {
          keyId: string;
          orderId: string;
          amountPaise: number;
          currency: string;
        };
      };

      if (!createRes.ok || !createJson.ok || !createJson.order) {
        setSubmitError(createJson.error ?? "Unable to initialize order.");
        setIsPlacingOrder(false);
        return;
      }

      const internalOrderId = createJson.order.id;

      // COD path -> order created cleanly with "COD - unpaid"
      if (createJson.paymentMethod === "cod") {
        try {
          window.sessionStorage.removeItem(CHECKOUT_DRAFT_KEY);
        } catch {
          // ignore
        }
        await refreshCart(shippingMethod);
        router.push(`/order/confirmation/${internalOrderId}`);
        return;
      }

      // Razorpay Test Mode modal flow
      const rzpPayload = createJson.razorpay;
      if (!rzpPayload) {
        setSubmitError("Missing Razorpay order payload from server.");
        setIsPlacingOrder(false);
        return;
      }

      const scriptReady = await loadRazorpayScript();
      if (!scriptReady || !window.Razorpay) {
        await fetch("/api/checkout/payment-failed", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            orderId: internalOrderId,
            razorpayOrderId: rzpPayload.orderId,
            reason: "Failed to load Razorpay Checkout script",
          }),
        });
        setSubmitError(
          "Could not load Razorpay Checkout script. Check your network and try again."
        );
        setIsPlacingOrder(false);
        return;
      }

      const rzp = new window.Razorpay({
        key: rzpPayload.keyId,
        amount: rzpPayload.amountPaise,
        currency: rzpPayload.currency,
        name: "VELZORA",
        description: `Test Order ${createJson.order.orderNumber}`,
        order_id: rzpPayload.orderId,
        prefill: {
          name: customer.fullName,
          email: customer.email,
          contact: `+91${customer.phone}`,
          method: instrumentHint,
        },
        theme: { color: "#0B0908" },
        modal: {
          ondismiss: () => {
            void fetch("/api/checkout/payment-failed", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                orderId: internalOrderId,
                razorpayOrderId: rzpPayload.orderId,
                reason: "Customer closed Razorpay checkout before completing payment.",
              }),
            });
            setSubmitError(
              "Payment window was closed. No charge was completed — you can retry payment below."
            );
            setIsPlacingOrder(false);
          },
        },
        handler: (response) => {
          void (async () => {
            try {
              const verifyRes = await fetch("/api/checkout/verify", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  orderId: internalOrderId,
                  razorpayOrderId: response.razorpay_order_id,
                  razorpayPaymentId: response.razorpay_payment_id,
                  razorpaySignature: response.razorpay_signature,
                }),
              });

              const verifyJson = (await verifyRes.json()) as {
                verified?: boolean;
                error?: string;
              };

              if (!verifyRes.ok || !verifyJson.verified) {
                setSubmitError(
                  verifyJson.error ??
                    "Payment signature verification failed. Webhook will determine final state."
                );
                setIsPlacingOrder(false);
                return;
              }

              try {
                window.sessionStorage.removeItem(CHECKOUT_DRAFT_KEY);
              } catch {
                // ignore
              }
              await refreshCart(shippingMethod);
              toast({
                variant: "success",
                title: "Signature Verified",
                description:
                  "Redirecting to order status (webhook confirmation will finalize payment).",
              });
              router.push(`/order/confirmation/${internalOrderId}`);
            } catch {
              setSubmitError("Unable to verify payment callback with server.");
              setIsPlacingOrder(false);
            }
          })();
        },
      });

      rzp.on("payment.failed", (failure) => {
        void fetch("/api/checkout/payment-failed", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            orderId: internalOrderId,
            razorpayOrderId:
              failure.error?.metadata?.order_id ?? rzpPayload.orderId,
            razorpayPaymentId: failure.error?.metadata?.payment_id,
            reason:
              failure.error?.description ?? "Razorpay payment failed in modal.",
          }),
        });
        setSubmitError(
          failure.error?.description ??
            "Payment attempt failed. You can retry or switch payment method."
        );
        setIsPlacingOrder(false);
      });

      rzp.open();
    } catch {
      setSubmitError("Unexpected error while starting checkout.");
      setIsPlacingOrder(false);
    }
  };

  if (isBootstrapping || (isSyncingCart && displayQuote.items.length === 0)) {
    return (
      <div className="mt-8 flex flex-col gap-6">
        <Skeleton className="h-14 w-full" rounded="card" />
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
          <Skeleton className="h-96 lg:col-span-8" rounded="card" />
          <Skeleton className="h-80 lg:col-span-4" rounded="card" />
        </div>
      </div>
    );
  }

  if (displayQuote.items.length === 0) {
    return (
      <div className="my-12 flex flex-col items-center justify-center gap-4 rounded-card border border-beige bg-pure-white px-6 py-16 text-center">
        <div className="flex h-14 w-14 items-center justify-center rounded-full border border-beige bg-warm-white text-muted-brown">
          <ShoppingBag className="h-6 w-6" aria-hidden="true" />
        </div>
        <h2 className="font-display text-2xl font-medium text-charcoal">
          Your shopping bag is empty
        </h2>
        <p className="max-w-md text-sm text-muted-brown">
          Add items to your bag before starting checkout.
        </p>
        <div className="mt-2 flex flex-wrap gap-3">
          <Link
            href="/shop"
            className="inline-flex h-11 items-center justify-center rounded-editorial bg-charcoal px-6 text-xs font-medium uppercase tracking-[0.12em] text-warm-white transition-colors hover:bg-charcoal/90"
          >
            Explore Shop All
          </Link>
          <Link
            href="/wishlist"
            className="inline-flex h-11 items-center justify-center rounded-editorial border border-beige bg-transparent px-6 text-xs font-medium uppercase tracking-[0.12em] text-charcoal transition-colors hover:bg-beige/40"
          >
            View Wishlist
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mt-6 flex flex-col gap-6">
      <CheckoutProgress
        activeStep={step}
        maxReachedStep={maxReachedStep}
        onStepSelect={(target) => setStep(target)}
      />

      {(!config.supabaseConfigured || !dbConfigured) && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-card border border-warning/40 bg-warning-bg p-4 text-sm text-warning"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-medium">
              Database not configured in <code>.env.local</code>
            </p>
            <p className="mt-0.5 text-xs">
              Order creation, live inventory locking, and payments require{" "}
              <code>NEXT_PUBLIC_SUPABASE_URL</code>,{" "}
              <code>NEXT_PUBLIC_SUPABASE_ANON_KEY</code>, and{" "}
              <code>SUPABASE_SERVICE_ROLE_KEY</code> (see{" "}
              <code>docs/SUPABASE_SETUP.md</code>).
            </p>
          </div>
        </div>
      )}

      {displayQuote.hasBlockingIssues && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-error/40 bg-error-bg/40 p-4 text-sm text-error"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle
              className="mt-0.5 h-5 w-5 shrink-0"
              aria-hidden="true"
            />
            <span>
              One or more items in your bag are out of stock or unavailable.
              Update your bag before completing checkout.
            </span>
          </div>
          <Link
            href="/cart"
            className="text-xs font-semibold uppercase tracking-[0.1em] underline underline-offset-4"
          >
            Review Bag
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Left: Active Checkout Step Panel */}
        <div className="lg:col-span-8">
          {/* STEP 1: CUSTOMER INFO */}
          {step === 1 && (
            <form
              onSubmit={handleStep1Next}
              className="flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-5 sm:p-7"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-beige pb-4">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                    Step 1 of 6
                  </p>
                  <h2 className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl">
                    Customer Information
                  </h2>
                </div>
                <Badge variant={isAuthenticated ? "success" : "demo"}>
                  {isAuthenticated ? "Signed In" : "Guest Checkout Preview"}
                </Badge>
              </div>

              {!isAuthenticated && (
                <div className="flex flex-col gap-3 rounded-editorial border border-beige bg-warm-white p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-start gap-3">
                    <UserCheck
                      className="mt-0.5 h-5 w-5 shrink-0 text-charcoal"
                      aria-hidden="true"
                    />
                    <div className="text-xs leading-relaxed text-charcoal">
                      <p className="font-semibold">
                        Have an account? Sign in to place and track orders.
                      </p>
                      <p className="mt-0.5 text-muted-brown">
                        Signing in preserves these details, loads your saved
                        Indian addresses, and automatically merges your guest bag.
                      </p>
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-wrap gap-2">
                    <Link
                      href="/auth/login?next=/checkout"
                      className="inline-flex h-9 items-center justify-center rounded-editorial bg-charcoal px-4 text-[11px] font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90"
                    >
                      Sign In
                    </Link>
                    <Link
                      href="/auth/register?next=/checkout"
                      className="inline-flex h-9 items-center justify-center rounded-editorial border border-beige bg-pure-white px-4 text-[11px] font-medium uppercase tracking-[0.1em] text-charcoal hover:border-charcoal"
                    >
                      Register
                    </Link>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input
                  label="Full Name"
                  required
                  value={customer.fullName}
                  onChange={(e) =>
                    setCustomer((c) => ({ ...c, fullName: e.target.value }))
                  }
                  placeholder="Aarav Sharma"
                  error={customerErrors.fullName}
                  containerClassName="sm:col-span-2"
                />
                <Input
                  label="Email Address"
                  type="email"
                  required
                  value={customer.email}
                  onChange={(e) =>
                    setCustomer((c) => ({ ...c, email: e.target.value }))
                  }
                  placeholder="aarav@example.com"
                  helperText="Used for order status & GST invoice receipt"
                  error={customerErrors.email}
                />
                <Input
                  label="Indian Mobile Number"
                  type="tel"
                  required
                  value={customer.phone}
                  onChange={(e) =>
                    setCustomer((c) => ({ ...c, phone: e.target.value }))
                  }
                  placeholder="9876543210"
                  helperText="10-digit mobile for courier OTP & Razorpay prefill"
                  error={customerErrors.phone}
                />
              </div>

              <div className="flex items-center justify-between gap-3 border-t border-beige pt-4">
                <Link
                  href="/cart"
                  className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-[0.1em] text-muted-brown hover:text-charcoal"
                >
                  <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  Back to Bag
                </Link>
                <Button
                  type="submit"
                  variant="primary"
                  rightIcon={<ArrowRight className="h-4 w-4" />}
                >
                  Continue to Address
                </Button>
              </div>
            </form>
          )}

          {/* STEP 2: DELIVERY ADDRESS */}
          {step === 2 && (
            <form
              onSubmit={handleStep2Next}
              className="flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-5 sm:p-7"
            >
              <div className="border-b border-beige pb-4">
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                  Step 2 of 6
                </p>
                <h2 className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl">
                  Delivery Address
                </h2>
              </div>

              {savedAddresses.length > 0 && (
                <div className="flex flex-col gap-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-[0.1em] text-charcoal">
                      Saved Indian Addresses
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedAddressId("custom");
                        setShippingAddress({
                          ...EMPTY_ADDRESS,
                          fullName: customer.fullName,
                          phone: customer.phone,
                        });
                      }}
                      className="cursor-pointer text-xs font-medium text-charcoal underline underline-offset-4"
                    >
                      + Enter New Address
                    </button>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {savedAddresses.map((addr) => {
                      const active = selectedAddressId === addr.id;
                      return (
                        <button
                          key={addr.id}
                          type="button"
                          onClick={() => handleSelectSavedAddress(addr)}
                          className={cn(
                            "flex cursor-pointer flex-col gap-1 rounded-editorial border p-3.5 text-left transition-colors",
                            active
                              ? "border-charcoal bg-warm-white"
                              : "border-beige bg-pure-white hover:border-muted-brown"
                          )}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-[0.08em] text-charcoal">
                              <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                              {addr.label}
                            </span>
                            {addr.isDefault && (
                              <Badge variant="outline" size="sm">
                                Default
                              </Badge>
                            )}
                          </div>
                          <p className="text-sm font-medium text-charcoal">
                            {addr.fullName}
                          </p>
                          <p className="text-xs text-muted-brown">
                            {addr.line1}
                            {addr.line2 ? `, ${addr.line2}` : ""}
                          </p>
                          <p className="text-xs text-muted-brown">
                            {addr.city}, {addr.state} — {addr.postalCode}
                          </p>
                          <p className="text-xs text-muted-brown">
                            Mobile: {addr.phone}
                          </p>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input
                  label="Recipient Full Name"
                  required
                  value={shippingAddress.fullName}
                  onChange={(e) => {
                    setSelectedAddressId("custom");
                    setShippingAddress((a) => ({ ...a, fullName: e.target.value }));
                  }}
                  error={addressErrors.fullName}
                />
                <Input
                  label="Delivery Contact Mobile"
                  type="tel"
                  required
                  value={shippingAddress.phone}
                  onChange={(e) => {
                    setSelectedAddressId("custom");
                    setShippingAddress((a) => ({ ...a, phone: e.target.value }));
                  }}
                  placeholder="9876543210"
                  error={addressErrors.phone}
                />
                <Input
                  label="Flat / House No., Building, Street"
                  required
                  value={shippingAddress.line1}
                  onChange={(e) => {
                    setSelectedAddressId("custom");
                    setShippingAddress((a) => ({ ...a, line1: e.target.value }));
                  }}
                  placeholder="402, Meridian Residences, Carter Road"
                  error={addressErrors.line1}
                  containerClassName="sm:col-span-2"
                />
                <Input
                  label="Area / Locality (Optional)"
                  value={shippingAddress.line2}
                  onChange={(e) =>
                    setShippingAddress((a) => ({ ...a, line2: e.target.value }))
                  }
                  placeholder="Bandra West"
                  error={addressErrors.line2}
                />
                <Input
                  label="Landmark (Optional)"
                  value={shippingAddress.landmark}
                  onChange={(e) =>
                    setShippingAddress((a) => ({
                      ...a,
                      landmark: e.target.value,
                    }))
                  }
                  placeholder="Near Promenade Garden"
                  error={addressErrors.landmark}
                />
                <Input
                  label="City / District"
                  required
                  value={shippingAddress.city}
                  onChange={(e) => {
                    setSelectedAddressId("custom");
                    setShippingAddress((a) => ({ ...a, city: e.target.value }));
                  }}
                  placeholder="Mumbai"
                  error={addressErrors.city}
                />
                <Select
                  label="State / Union Territory"
                  required
                  value={shippingAddress.state}
                  onChange={(e) => {
                    setSelectedAddressId("custom");
                    setShippingAddress((a) => ({ ...a, state: e.target.value }));
                  }}
                  options={INDIAN_STATE_SELECT_OPTIONS}
                  placeholder="Select State or UT"
                  error={addressErrors.state}
                />
                <Input
                  label="6-Digit Indian PIN Code"
                  required
                  maxLength={6}
                  inputMode="numeric"
                  value={shippingAddress.postalCode}
                  onChange={(e) => {
                    setSelectedAddressId("custom");
                    setShippingAddress((a) => ({
                      ...a,
                      postalCode: e.target.value,
                    }));
                  }}
                  placeholder="400050"
                  error={addressErrors.postalCode}
                />
                <Input
                  label="Customer GSTIN (Optional)"
                  maxLength={15}
                  value={shippingAddress.gstin}
                  onChange={(e) =>
                    setShippingAddress((a) => ({
                      ...a,
                      gstin: e.target.value.toUpperCase(),
                    }))
                  }
                  placeholder="27ABCDE1234F1Z5"
                  helperText="15-character GSTIN if claiming business input tax credit"
                  error={addressErrors.gstin}
                />
              </div>

              {isAuthenticated && selectedAddressId === "custom" && (
                <label className="flex cursor-pointer items-center gap-2.5 text-sm text-charcoal">
                  <input
                    type="checkbox"
                    checked={saveNewAddress}
                    onChange={(e) => setSaveNewAddress(e.target.checked)}
                    className="h-4 w-4 accent-charcoal"
                  />
                  <span>Save this address to my VELZORA account</span>
                </label>
              )}

              <div className="border-t border-beige pt-4">
                <label className="flex cursor-pointer items-center gap-2.5 text-sm text-charcoal">
                  <input
                    type="checkbox"
                    checked={billingSameAsShipping}
                    onChange={(e) => setBillingSameAsShipping(e.target.checked)}
                    className="h-4 w-4 accent-charcoal"
                  />
                  <span>Billing address is the same as delivery address</span>
                </label>

                {!billingSameAsShipping && (
                  <div className="mt-4 grid grid-cols-1 gap-4 rounded-editorial border border-beige bg-warm-white p-4 sm:grid-cols-2">
                    <Input
                      label="Billing Contact Name"
                      required
                      value={billingAddress.fullName}
                      onChange={(e) =>
                        setBillingAddress((a) => ({
                          ...a,
                          fullName: e.target.value,
                        }))
                      }
                      error={billingErrors.fullName}
                    />
                    <Input
                      label="Billing Mobile"
                      type="tel"
                      required
                      value={billingAddress.phone}
                      onChange={(e) =>
                        setBillingAddress((a) => ({
                          ...a,
                          phone: e.target.value,
                        }))
                      }
                      error={billingErrors.phone}
                    />
                    <Input
                      label="Billing Street Address"
                      required
                      value={billingAddress.line1}
                      onChange={(e) =>
                        setBillingAddress((a) => ({
                          ...a,
                          line1: e.target.value,
                        }))
                      }
                      error={billingErrors.line1}
                      containerClassName="sm:col-span-2"
                    />
                    <Input
                      label="Billing City"
                      required
                      value={billingAddress.city}
                      onChange={(e) =>
                        setBillingAddress((a) => ({
                          ...a,
                          city: e.target.value,
                        }))
                      }
                      error={billingErrors.city}
                    />
                    <Select
                      label="Billing State / UT"
                      required
                      value={billingAddress.state}
                      onChange={(e) =>
                        setBillingAddress((a) => ({
                          ...a,
                          state: e.target.value,
                        }))
                      }
                      options={INDIAN_STATE_SELECT_OPTIONS}
                      placeholder="Select State or UT"
                      error={billingErrors.state}
                    />
                    <Input
                      label="Billing PIN Code"
                      required
                      maxLength={6}
                      inputMode="numeric"
                      value={billingAddress.postalCode}
                      onChange={(e) =>
                        setBillingAddress((a) => ({
                          ...a,
                          postalCode: e.target.value,
                        }))
                      }
                      error={billingErrors.postalCode}
                    />
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between gap-3 border-t border-beige pt-4">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => setStep(1)}
                  leftIcon={<ArrowLeft className="h-4 w-4" />}
                >
                  Customer Info
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  rightIcon={<ArrowRight className="h-4 w-4" />}
                >
                  Continue to Shipping
                </Button>
              </div>
            </form>
          )}

          {/* STEP 3: SHIPPING METHOD */}
          {step === 3 && (
            <div className="flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-5 sm:p-7">
              <div className="border-b border-beige pb-4">
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                  Step 3 of 6
                </p>
                <h2 className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl">
                  Shipping Method
                </h2>
              </div>

              <div className="flex flex-col gap-3">
                {SHIPPING_METHODS.map((method) => {
                  const netMerchandise = Math.max(
                    0,
                    baseQuote.subtotal - baseQuote.discountAmount
                  );
                  const fee = calculateShippingFee(netMerchandise, method.id);
                  const selected = shippingMethod === method.id;

                  return (
                    <label
                      key={method.id}
                      className={cn(
                        "flex cursor-pointer items-start justify-between gap-4 rounded-card border p-4 transition-colors sm:p-5",
                        selected
                          ? "border-charcoal bg-warm-white"
                          : "border-beige bg-pure-white hover:border-muted-brown"
                      )}
                    >
                      <div className="flex items-start gap-3">
                        <input
                          type="radio"
                          name="shippingMethod"
                          value={method.id}
                          checked={selected}
                          onChange={() => setShippingMethod(method.id)}
                          className="mt-1 h-4 w-4 accent-charcoal"
                        />
                        <div>
                          <div className="flex items-center gap-2">
                            <Truck
                              className="h-4 w-4 text-charcoal"
                              aria-hidden="true"
                            />
                            <span className="font-medium text-charcoal">
                              {method.name}
                            </span>
                          </div>
                          <p className="mt-0.5 text-xs font-medium text-muted-brown">
                            {method.etaLabel}
                          </p>
                          <p className="mt-1 text-xs text-muted-brown">
                            {method.description}
                          </p>
                        </div>
                      </div>
                      <span className="shrink-0 font-semibold text-charcoal tabular-nums">
                        {fee === 0 ? "Free" : formatINR(fee)}
                      </span>
                    </label>
                  );
                })}
              </div>

              <div className="flex items-center justify-between gap-3 border-t border-beige pt-4">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => setStep(2)}
                  leftIcon={<ArrowLeft className="h-4 w-4" />}
                >
                  Delivery Address
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  onClick={() => advanceToStep(4)}
                  rightIcon={<ArrowRight className="h-4 w-4" />}
                >
                  Review Order Summary
                </Button>
              </div>
            </div>
          )}

          {/* STEP 4: ORDER SUMMARY */}
          {step === 4 && (
            <div className="flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-5 sm:p-7">
              <div className="border-b border-beige pb-4">
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                  Step 4 of 6
                </p>
                <h2 className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl">
                  Review Order Summary
                </h2>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="rounded-editorial border border-beige bg-warm-white p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-[0.1em] text-muted-brown">
                      Customer & Contact
                    </span>
                    <button
                      type="button"
                      onClick={() => setStep(1)}
                      className="cursor-pointer text-xs font-medium text-charcoal underline underline-offset-4"
                    >
                      Edit
                    </button>
                  </div>
                  <p className="mt-2 text-sm font-medium text-charcoal">
                    {customer.fullName}
                  </p>
                  <p className="text-xs text-muted-brown">{customer.email}</p>
                  <p className="text-xs text-muted-brown">+91 {customer.phone}</p>
                </div>

                <div className="rounded-editorial border border-beige bg-warm-white p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-[0.1em] text-muted-brown">
                      Delivery Address
                    </span>
                    <button
                      type="button"
                      onClick={() => setStep(2)}
                      className="cursor-pointer text-xs font-medium text-charcoal underline underline-offset-4"
                    >
                      Edit
                    </button>
                  </div>
                  <p className="mt-2 text-sm font-medium text-charcoal">
                    {shippingAddress.fullName}
                  </p>
                  <p className="text-xs text-muted-brown">
                    {shippingAddress.line1}
                    {shippingAddress.line2 ? `, ${shippingAddress.line2}` : ""}
                  </p>
                  <p className="text-xs text-muted-brown">
                    {shippingAddress.city}, {shippingAddress.state} —{" "}
                    {shippingAddress.postalCode}
                  </p>
                  {shippingAddress.gstin && (
                    <p className="mt-1 text-[11px] font-mono text-muted-brown">
                      GSTIN: {shippingAddress.gstin}
                    </p>
                  )}
                </div>
              </div>

              {/* Line Items Snapshot */}
              <div className="flex flex-col gap-3">
                <span className="text-xs font-semibold uppercase tracking-[0.1em] text-muted-brown">
                  Items ({displayQuote.itemCount})
                </span>
                <ul className="divide-y divide-beige rounded-editorial border border-beige">
                  {displayQuote.items.map((item) => (
                    <li
                      key={`${item.productId}::${item.variantId ?? ""}`}
                      className="flex items-center justify-between gap-3 p-3.5"
                    >
                      <div className="flex items-center gap-3">
                        <div className="relative h-14 w-12 shrink-0 overflow-hidden rounded-subtle bg-beige-soft">
                          <Image
                            src={item.image}
                            alt={item.imageAlt}
                            fill
                            sizes="48px"
                            className="object-cover"
                          />
                        </div>
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-charcoal">
                            {item.name}
                          </p>
                          <p className="text-xs text-muted-brown">
                            {item.brand} · {item.size} · {item.color} · Qty{" "}
                            {item.quantity}
                          </p>
                        </div>
                      </div>
                      <span className="shrink-0 text-sm font-semibold text-charcoal tabular-nums">
                        {formatINR(item.lineTotal)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium uppercase tracking-[0.08em] text-charcoal">
                  Delivery Instructions (Optional)
                </label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  maxLength={400}
                  placeholder="Gate security code, preferred call timing, or gift note..."
                  className="w-full rounded-editorial border border-beige bg-pure-white px-3.5 py-2.5 text-sm text-charcoal placeholder:text-muted-brown/70 focus:border-charcoal focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-between gap-3 border-t border-beige pt-4">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => setStep(3)}
                  leftIcon={<ArrowLeft className="h-4 w-4" />}
                >
                  Shipping Method
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  onClick={() => advanceToStep(5)}
                  rightIcon={<ArrowRight className="h-4 w-4" />}
                >
                  Proceed to Payment
                </Button>
              </div>
            </div>
          )}

          {/* STEP 5: PAYMENT (RAZORPAY TEST MODE ONLY + COD) */}
          {step === 5 && (
            <div className="flex flex-col gap-6 rounded-card border border-beige bg-pure-white p-5 sm:p-7">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-beige pb-4">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-brown">
                    Step 5 of 6
                  </p>
                  <h2 className="mt-1 font-display text-2xl font-medium text-charcoal sm:text-3xl">
                    Payment Method
                  </h2>
                </div>
                <Badge variant="warning" size="sm">
                  Razorpay Test Mode Only
                </Badge>
              </div>

              {config.liveKeyBlocked && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-editorial border border-error/40 bg-error-bg/50 p-4 text-xs text-error"
                >
                  <AlertCircle
                    className="mt-0.5 h-4 w-4 shrink-0"
                    aria-hidden="true"
                  />
                  <div>
                    <p className="font-semibold">
                      Live Razorpay key detected and blocked
                    </p>
                    <p className="mt-0.5">
                      Replace <code>NEXT_PUBLIC_RAZORPAY_KEY_ID</code> with a{" "}
                      <code>rzp_test_...</code> key. Live mode is intentionally
                      disabled in this phase.
                    </p>
                  </div>
                </div>
              )}

              {!config.razorpayConfigured && !config.liveKeyBlocked && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-editorial border border-warning/40 bg-warning-bg p-4 text-xs text-warning"
                >
                  <AlertCircle
                    className="mt-0.5 h-4 w-4 shrink-0"
                    aria-hidden="true"
                  />
                  <div>
                    <p className="font-semibold">
                      Payments not configured (Test Mode keys missing)
                    </p>
                    <p className="mt-0.5 leading-relaxed">
                      Add{" "}
                      <code>{config.missingRazorpayVars.join(", ")}</code> in{" "}
                      <code>.env.local</code> (using <code>rzp_test_...</code>) to
                      enable UPI, Card, and Netbanking checkout. See{" "}
                      <code>docs/RAZORPAY_SETUP.md</code>.
                    </p>
                  </div>
                </div>
              )}

              <div className="flex flex-col gap-3">
                {/* Razorpay: UPI */}
                <label
                  className={cn(
                    "flex items-start justify-between gap-4 rounded-card border p-4 transition-colors",
                    !config.razorpayConfigured
                      ? "cursor-not-allowed border-beige/60 bg-warm-white/40 opacity-60"
                      : paymentMethod === "razorpay" && instrumentHint === "upi"
                        ? "cursor-pointer border-charcoal bg-warm-white"
                        : "cursor-pointer border-beige bg-pure-white hover:border-muted-brown"
                  )}
                >
                  <div className="flex items-start gap-3">
                    <input
                      type="radio"
                      name="paymentSelection"
                      disabled={!config.razorpayConfigured}
                      checked={
                        paymentMethod === "razorpay" && instrumentHint === "upi"
                      }
                      onChange={() => {
                        setPaymentMethod("razorpay");
                        setInstrumentHint("upi");
                      }}
                      className="mt-1 h-4 w-4 accent-charcoal"
                    />
                    <div>
                      <div className="flex items-center gap-2">
                        <Smartphone
                          className="h-4 w-4 text-charcoal"
                          aria-hidden="true"
                        />
                        <span className="font-medium text-charcoal">
                          UPI (Google Pay, PhonePe, BHIM, Paytm)
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-muted-brown">
                        Instant UPI payment via Razorpay Test Checkout (use{" "}
                        <code>success@razorpay</code> in test mode).
                      </p>
                    </div>
                  </div>
                  <Badge variant="outline" size="sm">
                    Razorpay
                  </Badge>
                </label>

                {/* Razorpay: Cards */}
                <label
                  className={cn(
                    "flex items-start justify-between gap-4 rounded-card border p-4 transition-colors",
                    !config.razorpayConfigured
                      ? "cursor-not-allowed border-beige/60 bg-warm-white/40 opacity-60"
                      : paymentMethod === "razorpay" && instrumentHint === "card"
                        ? "cursor-pointer border-charcoal bg-warm-white"
                        : "cursor-pointer border-beige bg-pure-white hover:border-muted-brown"
                  )}
                >
                  <div className="flex items-start gap-3">
                    <input
                      type="radio"
                      name="paymentSelection"
                      disabled={!config.razorpayConfigured}
                      checked={
                        paymentMethod === "razorpay" &&
                        instrumentHint === "card"
                      }
                      onChange={() => {
                        setPaymentMethod("razorpay");
                        setInstrumentHint("card");
                      }}
                      className="mt-1 h-4 w-4 accent-charcoal"
                    />
                    <div>
                      <div className="flex items-center gap-2">
                        <CreditCard
                          className="h-4 w-4 text-charcoal"
                          aria-hidden="true"
                        />
                        <span className="font-medium text-charcoal">
                          Credit & Debit Cards (Visa, Mastercard, RuPay)
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-muted-brown">
                        Encrypted card checkout processed securely through
                        Razorpay Test Mode.
                      </p>
                    </div>
                  </div>
                  <Badge variant="outline" size="sm">
                    Razorpay
                  </Badge>
                </label>

                {/* Razorpay: Net Banking */}
                <label
                  className={cn(
                    "flex items-start justify-between gap-4 rounded-card border p-4 transition-colors",
                    !config.razorpayConfigured
                      ? "cursor-not-allowed border-beige/60 bg-warm-white/40 opacity-60"
                      : paymentMethod === "razorpay" &&
                          instrumentHint === "netbanking"
                        ? "cursor-pointer border-charcoal bg-warm-white"
                        : "cursor-pointer border-beige bg-pure-white hover:border-muted-brown"
                  )}
                >
                  <div className="flex items-start gap-3">
                    <input
                      type="radio"
                      name="paymentSelection"
                      disabled={!config.razorpayConfigured}
                      checked={
                        paymentMethod === "razorpay" &&
                        instrumentHint === "netbanking"
                      }
                      onChange={() => {
                        setPaymentMethod("razorpay");
                        setInstrumentHint("netbanking");
                      }}
                      className="mt-1 h-4 w-4 accent-charcoal"
                    />
                    <div>
                      <div className="flex items-center gap-2">
                        <Building2
                          className="h-4 w-4 text-charcoal"
                          aria-hidden="true"
                        />
                        <span className="font-medium text-charcoal">
                          Net Banking (HDFC, ICICI, SBI, Axis & 50+ banks)
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-muted-brown">
                        Simulate bank authorization via Razorpay Test Netbanking.
                      </p>
                    </div>
                  </div>
                  <Badge variant="outline" size="sm">
                    Razorpay
                  </Badge>
                </label>

                {/* Cash on Delivery (COD) */}
                {config.codEnabled && (
                  <label
                    className={cn(
                      "flex items-start justify-between gap-4 rounded-card border p-4 transition-colors",
                      !isCodAvailable
                        ? "cursor-not-allowed border-beige/60 bg-warm-white/40 opacity-60"
                        : paymentMethod === "cod"
                          ? "cursor-pointer border-charcoal bg-warm-white"
                          : "cursor-pointer border-beige bg-pure-white hover:border-muted-brown"
                    )}
                  >
                    <div className="flex items-start gap-3">
                      <input
                        type="radio"
                        name="paymentSelection"
                        disabled={!isCodAvailable}
                        checked={paymentMethod === "cod"}
                        onChange={() => setPaymentMethod("cod")}
                        className="mt-1 h-4 w-4 accent-charcoal"
                      />
                      <div>
                        <div className="flex items-center gap-2">
                          <Banknote
                            className="h-4 w-4 text-charcoal"
                            aria-hidden="true"
                          />
                          <span className="font-medium text-charcoal">
                            Cash on Delivery (COD)
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-muted-brown">
                          {codOverLimit && config.codMaxOrderValue
                            ? `Unavailable for orders above ${formatINR(config.codMaxOrderValue)}.`
                            : `Pay in cash or UPI upon delivery. Order initializes with status “${COD_CONFIG.displayPaymentStatus}”.`}
                        </p>
                      </div>
                    </div>
                    <Badge variant="demo" size="sm">
                      {COD_CONFIG.displayPaymentStatus}
                    </Badge>
                  </label>
                )}
              </div>

              {!isAuthenticated && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-editorial border border-beige bg-warm-white p-4">
                  <span className="text-xs text-charcoal">
                    Sign in is required to record your order and verify payment.
                  </span>
                  <Link
                    href="/auth/login?next=/checkout"
                    className="inline-flex h-9 items-center justify-center rounded-editorial bg-charcoal px-4 text-[11px] font-medium uppercase tracking-[0.1em] text-warm-white hover:bg-charcoal/90"
                  >
                    Sign In to Complete Order
                  </Link>
                </div>
              )}

              {submitError && (
                <div
                  role="alert"
                  className="rounded-editorial border border-error/40 bg-error-bg/50 px-4 py-3 text-xs text-error"
                >
                  {submitError}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-beige pt-4">
                <Button
                  type="button"
                  variant="ghost"
                  disabled={isPlacingOrder}
                  onClick={() => setStep(4)}
                  leftIcon={<ArrowLeft className="h-4 w-4" />}
                >
                  Order Summary
                </Button>

                <Button
                  type="button"
                  variant="primary"
                  size="lg"
                  isLoading={isPlacingOrder}
                  disabled={
                    !config.supabaseConfigured ||
                    !dbConfigured ||
                    !isAuthenticated ||
                    displayQuote.hasBlockingIssues ||
                    (paymentMethod === "razorpay" && !config.razorpayConfigured) ||
                    (paymentMethod === "cod" && !isCodAvailable)
                  }
                  onClick={() => void handlePlaceOrder()}
                  leftIcon={<Lock className="h-4 w-4" />}
                >
                  {paymentMethod === "cod"
                    ? `Place COD Order · ${formatINR(displayQuote.total)}`
                    : `Pay ${formatINR(displayQuote.total)} (Razorpay Test)`}
                </Button>
              </div>
            </div>
          )}
        </div>

        {/* Right: Persistent Editorial Order Summary */}
        <aside className="lg:col-span-4">
          <div className="sticky top-24 flex flex-col gap-5 rounded-card border border-beige bg-pure-white p-5 sm:p-6">
            <div className="flex items-center justify-between gap-2 border-b border-beige pb-3">
              <h2 className="font-display text-2xl font-medium text-charcoal">
                Order Total
              </h2>
              <ShieldCheck
                className="h-4 w-4 text-muted-brown"
                aria-hidden="true"
              />
            </div>

            <CouponForm
              appliedCoupon={displayQuote.appliedCoupon}
              couponError={displayQuote.couponError}
              isApplying={isSyncingCart}
              onApply={(code) => void applyCoupon(code)}
              onRemove={() => void removeCoupon()}
            />

            <div className="border-t border-beige pt-4">
              <CartSummary
                quote={displayQuote}
                showTaxBreakdown
                serverVerified={dbConfigured && config.supabaseConfigured}
              />
            </div>

            <div className="flex items-start gap-2 rounded-editorial bg-warm-white p-3 text-[11px] text-muted-brown">
              <CheckCircle2
                className="mt-0.5 h-3.5 w-3.5 shrink-0 text-charcoal"
                aria-hidden="true"
              />
              <span>
                Amounts are always recalculated on the server from Postgres
                before Razorpay or COD confirmation.
              </span>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
