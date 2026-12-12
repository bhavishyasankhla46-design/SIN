import assert from "node:assert/strict";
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

async function main() {
  const {
    CART_LIMITS,
    SHIPPING_CONFIG,
    TAX_CONFIG,
    calculateShippingFee,
  } = loadTsModule("lib/config/commerce.ts");

  assert.equal(SHIPPING_CONFIG.currency, "INR");
  assert.equal(SHIPPING_CONFIG.freeShippingThreshold, 2999);
  assert.equal(SHIPPING_CONFIG.flatShippingFee, 149);
  assert.equal(CART_LIMITS.maxQuantityPerVariant, 10);
  assert.ok(TAX_CONFIG.placeholderLabel.includes("GST"));

  assert.equal(calculateShippingFee(0), 0);
  assert.equal(calculateShippingFee(-100), 0);
  assert.equal(calculateShippingFee(1), 149);
  assert.equal(calculateShippingFee(2998), 149);
  assert.equal(calculateShippingFee(2999), 0);
  assert.equal(calculateShippingFee(7500), 0);

  const { computeServerCartQuote, evaluateCouponAgainstSubtotal } =
    loadTsModule("lib/cart/serverPricing.ts");

  const emptyQuote = await computeServerCartQuote([]);
  assert.equal(emptyQuote.itemCount, 0);
  assert.equal(emptyQuote.subtotal, 0);
  assert.equal(emptyQuote.shippingAmount, 0);
  assert.equal(emptyQuote.total, 0);
  assert.equal(emptyQuote.hasBlockingIssues, false);

  // Confirm missing Supabase config raises SupabaseConfigError rather than faking coupon validity
  const origUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const origKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  delete process.env.NEXT_PUBLIC_SUPABASE_URL;
  delete process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  await assert.rejects(
    () => evaluateCouponAgainstSubtotal("VELZORA10", 5000),
    (err) => err && err.code === "SUPABASE_NOT_CONFIGURED"
  );

  if (origUrl !== undefined) process.env.NEXT_PUBLIC_SUPABASE_URL = origUrl;
  if (origKey !== undefined) process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = origKey;

  // Verify no client cart/wishlist files reference service role or admin helpers
  const clientFiles = [
    "components/layout/StorefrontProvider.tsx",
    "components/cart/CartDrawer.tsx",
    "components/cart/CartItemRow.tsx",
    "components/cart/CartSummary.tsx",
    "components/cart/CouponForm.tsx",
    "app/cart/page.tsx",
    "app/wishlist/page.tsx",
  ];
  for (const rel of clientFiles) {
    const content = fs.readFileSync(path.join(ROOT, rel), "utf8");
    assert.equal(
      content.includes("SUPABASE_SERVICE_ROLE_KEY"),
      false,
      `${rel} must never reference SUPABASE_SERVICE_ROLE_KEY`
    );
    assert.equal(
      content.includes("createSupabaseAdminClient"),
      false,
      `${rel} must never reference createSupabaseAdminClient`
    );
  }

  console.log("PASS: commerce config, server quote guard, and client-secret assertions verified.");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
