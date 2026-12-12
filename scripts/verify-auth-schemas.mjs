import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import ts from "typescript";

const require = createRequire(import.meta.url);
const ROOT = process.cwd();

function loadTsModule(relPath) {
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
  const localRequire = (spec) => {
    if (spec.startsWith("@/")) {
      return loadTsModule(spec.slice(2) + ".ts");
    }
    return require(spec);
  };
  const fn = new Function("require", "module", "exports", transpiled);
  fn(localRequire, mod, mod.exports);
  return mod.exports;
}

const { INDIAN_STATES_AND_UTS, isSafeRedirectPath, normalizeIndianPhone } =
  loadTsModule("lib/constants/india.ts");
const {
  addressSchema,
  changePasswordSchema,
  loginSchema,
  profileUpdateSchema,
  registerSchema,
} = loadTsModule("lib/validation/auth.ts");

// 1. Indian states & UTs count (28 states + 8 UTs = 36)
assert.equal(INDIAN_STATES_AND_UTS.length, 36);

// 2. Open redirect protection
assert.equal(isSafeRedirectPath("/account"), "/account");
assert.equal(isSafeRedirectPath("/checkout?step=2"), "/checkout?step=2");
assert.equal(isSafeRedirectPath("//evil.com"), "/account");
assert.equal(isSafeRedirectPath("https://evil.com"), "/account");

// 3. Phone normalization & validation
assert.equal(normalizeIndianPhone("+91 98765-43210"), "9876543210");
assert.equal(profileUpdateSchema.safeParse({ fullName: "Ananya", phone: "+91 9876543210" }).success, true);
assert.equal(profileUpdateSchema.safeParse({ fullName: "Ananya", phone: "1234567890" }).success, false);

// 4. Address PIN & State validation
assert.equal(
  addressSchema.safeParse({
    label: "Home",
    fullName: "Aarav Sharma",
    phone: "9876543210",
    line1: "402 Heritage Residency",
    city: "Mumbai",
    state: "Maharashtra",
    postalCode: "400001",
  }).success,
  true
);
assert.equal(
  addressSchema.safeParse({
    label: "Home",
    fullName: "Aarav Sharma",
    phone: "9876543210",
    line1: "402 Heritage Residency",
    city: "Mumbai",
    state: "California",
    postalCode: "012345",
  }).success,
  false
);

// 5. Auth schemas
assert.equal(loginSchema.safeParse({ email: "bad", password: "" }).success, false);
assert.equal(
  registerSchema.safeParse({
    fullName: "Rohan",
    email: "rohan@example.in",
    phone: "9876543210",
    password: "Password1",
    confirmPassword: "Password2",
  }).success,
  false
);
assert.equal(
  changePasswordSchema.safeParse({
    currentPassword: "OldPassword1",
    newPassword: "OldPassword1",
    confirmNewPassword: "OldPassword1",
  }).success,
  false
);

console.log("PASS: All 36 Indian states/UTs, redirect safety, and Zod auth/address schemas verified.");
