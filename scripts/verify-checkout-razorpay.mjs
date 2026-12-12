import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import ts from "typescript";

const require = createRequire(import.meta.url);
const ROOT = process.cwd();
const moduleCache = new Map();

function loadTsModule(relPath) {
  if (moduleCache.has(relPath)) return moduleCache.get(relPath);

  const abs = path.join(ROOT, relPath);
  const src = fs.readFileSync(abs, "utf8");
  const transpiled = ts.transpileModule(src, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      esModuleInterop: true,
    },
  }).outputText;

  const mod = { exports: {} };
  moduleCache.set(relPath, mod.exports);

  const localRequire = (spec) => {
    if (spec === "server-only") return {};
    if (spec.startsWith("@/") || spec.startsWith(".")) {
      const base = spec.startsWith("@/")
        ? spec.slice(2)
        : path.relative(ROOT, path.resolve(path.dirname(abs), spec));
      const tsPath = `${base}.ts`;
      const indexTsPath = path.join(base, "index.ts");
      if (fs.existsSync(path.join(ROOT, tsPath))) {
        return loadTsModule(tsPath);
      }
      if (fs.existsSync(path.join(ROOT, indexTsPath))) {
        return loadTsModule(indexTsPath);
      }
    }
    return require(spec);
  };

  const fn = new Function("require", "module", "exports", transpiled);
  fn(localRequire, mod, mod.exports);
  moduleCache.set(relPath, mod.exports);
  return mod.exports;
}

const { COD_CONFIG, calculateShippingFee } = loadTsModule(
  "lib/config/commerce.ts"
);
const {
  getCheckoutConfigSnapshot,
  getRazorpayServerCredentials,
} = loadTsModule("lib/razorpay/env.ts");
const {
  verifyRazorpayCheckoutSignature,
  verifyRazorpayWebhookSignature,
} = loadTsModule("lib/razorpay/server.ts");
const { createCheckoutOrderSchema } = loadTsModule(
  "lib/validation/checkout.ts"
);

// 1. Shipping methods
assert.equal(calculateShippingFee(2998, "standard"), 149);
assert.equal(calculateShippingFee(2999, "standard"), 0);
assert.equal(calculateShippingFee(10000, "express"), 249);
assert.equal(COD_CONFIG.displayPaymentStatus, "COD - unpaid");

// 2. Test-Mode-Only Razorpay Env Checks
const origKeyId = process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID;
const origSecret = process.env.RAZORPAY_KEY_SECRET;
const origWebhook = process.env.RAZORPAY_WEBHOOK_SECRET;

// Live key MUST be blocked
process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID = "rzp_live_blocked_example";
process.env.RAZORPAY_KEY_SECRET = "dummy_secret";
process.env.RAZORPAY_WEBHOOK_SECRET = "dummy_webhook_secret";

const liveSnap = getCheckoutConfigSnapshot();
assert.equal(liveSnap.liveKeyBlocked, true);
assert.equal(liveSnap.razorpayConfigured, false);
assert.equal(liveSnap.testModeOnly, true);
assert.throws(
  () => getRazorpayServerCredentials(),
  (err) => err && err.code === "RAZORPAY_LIVE_KEY_BLOCKED"
);

// Valid test key + secrets -> configured & HMAC signature checks pass/fail accurately
process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID = "rzp_test_valid_example";
process.env.RAZORPAY_KEY_SECRET = "test_secret_123456";
process.env.RAZORPAY_WEBHOOK_SECRET = "webhook_secret_abcdef";

const testSnap = getCheckoutConfigSnapshot();
assert.equal(testSnap.liveKeyBlocked, false);
assert.equal(testSnap.razorpayConfigured, true);
assert.equal(testSnap.webhookConfigured, true);

const sampleOrderId = "order_Test123456";
const samplePaymentId = "pay_Test987654";
const validCallbackSig = crypto
  .createHmac("sha256", "test_secret_123456")
  .update(`${sampleOrderId}|${samplePaymentId}`)
  .digest("hex");

assert.equal(
  verifyRazorpayCheckoutSignature({
    razorpayOrderId: sampleOrderId,
    razorpayPaymentId: samplePaymentId,
    razorpaySignature: validCallbackSig,
  }),
  true
);
assert.equal(
  verifyRazorpayCheckoutSignature({
    razorpayOrderId: sampleOrderId,
    razorpayPaymentId: samplePaymentId,
    razorpaySignature: "0".repeat(validCallbackSig.length),
  }),
  false
);

const rawWebhookBody = JSON.stringify({
  event: "payment.captured",
  payload: { payment: { entity: { id: samplePaymentId, order_id: sampleOrderId } } },
});
const validWebhookSig = crypto
  .createHmac("sha256", "webhook_secret_abcdef")
  .update(rawWebhookBody)
  .digest("hex");

assert.equal(verifyRazorpayWebhookSignature(rawWebhookBody, validWebhookSig), true);
assert.equal(
  verifyRazorpayWebhookSignature(rawWebhookBody + " ", validWebhookSig),
  false
);

// Restore env
if (origKeyId === undefined) delete process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID;
else process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID = origKeyId;
if (origSecret === undefined) delete process.env.RAZORPAY_KEY_SECRET;
else process.env.RAZORPAY_KEY_SECRET = origSecret;
if (origWebhook === undefined) delete process.env.RAZORPAY_WEBHOOK_SECRET;
else process.env.RAZORPAY_WEBHOOK_SECRET = origWebhook;

// 3. Checkout Zod payload validation
assert.equal(
  createCheckoutOrderSchema.safeParse({
    customer: {
      fullName: "Ananya Verma",
      email: "ananya@example.com",
      phone: "+91 98765 43210",
    },
    shippingAddress: {
      fullName: "Ananya Verma",
      phone: "9876543210",
      line1: "14, Residency Road, Ashok Nagar",
      city: "Bengaluru",
      state: "Karnataka",
      postalCode: "560025",
      gstin: "",
    },
    billingSameAsShipping: true,
    shippingMethod: "standard",
    paymentMethod: "razorpay",
    instrumentHint: "upi",
  }).success,
  true
);

assert.equal(
  createCheckoutOrderSchema.safeParse({
    customer: {
      fullName: "A",
      email: "bad-email",
      phone: "1234567890",
    },
    shippingAddress: {
      fullName: "Ananya Verma",
      phone: "9876543210",
      line1: "14, Residency Road",
      city: "Bengaluru",
      state: "InvalidState",
      postalCode: "012345",
    },
    billingSameAsShipping: true,
    shippingMethod: "standard",
    paymentMethod: "cod",
  }).success,
  false
);

// 4. Secret boundary audit across client checkout components
const clientFiles = [
  "components/checkout/CheckoutClient.tsx",
  "components/checkout/OrderConfirmationClient.tsx",
  "components/checkout/CheckoutProgress.tsx",
  "app/checkout/page.tsx",
];
for (const rel of clientFiles) {
  const src = fs.readFileSync(path.join(ROOT, rel), "utf8");
  assert.equal(src.includes("process.env.RAZORPAY_KEY_SECRET"), false);
  assert.equal(src.includes("process.env.RAZORPAY_WEBHOOK_SECRET"), false);
  assert.equal(src.includes("process.env.SUPABASE_SERVICE_ROLE_KEY"), false);
}

console.log(
  "PASS: checkout validation, test-mode-only guard, raw webhook HMAC, and client secret boundary verified."
);
