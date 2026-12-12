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
    if (spec.startsWith("@/") || spec.startsWith(".")) {
      const base = spec.startsWith("@/")
        ? spec.slice(2)
        : path.relative(ROOT, path.resolve(path.dirname(abs), spec));
      return loadTsModule(`${base}.ts`);
    }
    return require(spec);
  };
  const fn = new Function("require", "module", "exports", transpiled);
  fn(localRequire, mod, mod.exports);
  return mod.exports;
}

function walkFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walkFiles(full));
    else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
      out.push(full);
    }
  }
  return out;
}

// 1. Verify Contact Form schema
const { contactMessageSchema } = loadTsModule("lib/validation/contact.ts");
assert.equal(
  contactMessageSchema.safeParse({
    name: "Diya Kulkarni",
    email: "diya@example.com",
    phone: "+91 9876543210",
    subject: "Order status query",
    orderNumber: "VLZ-20261209-123456",
    message: "Please share updated tracking details for my shipment.",
  }).success,
  true
);
assert.equal(
  contactMessageSchema.safeParse({
    name: "D",
    email: "invalid",
    phone: "123",
    subject: "Hi",
    message: "Short",
  }).success,
  false
);

// 2. Verify every internal navigation link resolves to an existing Next.js route
const appPages = walkFiles(path.join(ROOT, "app"))
  .filter((f) => f.endsWith("page.tsx"))
  .map((f) => {
    const rel = path
      .relative(path.join(ROOT, "app"), path.dirname(f))
      .replace(/\\/g, "/");
    return rel === "" ? "/" : `/${rel}`;
  });

function matchesAppRoute(hrefPath) {
  const clean = hrefPath.split("#")[0].split("?")[0] || "/";
  if (appPages.includes(clean)) return true;

  const segs = clean.split("/").filter(Boolean);
  for (const route of appPages) {
    const routeSegs = route.split("/").filter(Boolean);
    if (routeSegs.length !== segs.length) continue;
    const ok = routeSegs.every(
      (rSeg, i) => rSeg.startsWith("[") || rSeg === segs[i]
    );
    if (ok) return true;
  }
  return false;
}

const linkCheckFiles = [
  "data/navigation.ts",
  "components/layout/Header.tsx",
  "components/layout/HeaderAccountMenu.tsx",
  "components/layout/Footer.tsx",
  "app/about/page.tsx",
  "app/support/page.tsx",
  "app/policies/page.tsx",
  "app/faq/page.tsx",
  "app/contact/page.tsx",
];

let checkedLinks = 0;
for (const rel of linkCheckFiles) {
  const src = fs.readFileSync(path.join(ROOT, rel), "utf8");
  const matches = src.matchAll(/href\s*[:=]\s*"(\/[^"]*)"/g);
  for (const match of matches) {
    checkedLinks += 1;
    const href = match[1];
    assert.ok(
      matchesAppRoute(href),
      `Dead internal route "${href}" found in ${rel}`
    );
  }
}
assert.ok(checkedLinks >= 25);

// 3. Scan every "use client" component/page across the whole codebase for secrets
const allClientFiles = [
  ...walkFiles(path.join(ROOT, "app")),
  ...walkFiles(path.join(ROOT, "components")),
].filter((filePath) => {
  const head = fs.readFileSync(filePath, "utf8").slice(0, 120);
  return head.includes('"use client"') || head.includes("'use client'");
});

for (const abs of allClientFiles) {
  const src = fs.readFileSync(abs, "utf8");
  const rel = path.relative(ROOT, abs);
  assert.equal(
    src.includes("process.env.SUPABASE_SERVICE_ROLE_KEY"),
    false,
    `${rel} must never reference SUPABASE_SERVICE_ROLE_KEY`
  );
  assert.equal(
    src.includes("process.env.RAZORPAY_KEY_SECRET"),
    false,
    `${rel} must never reference RAZORPAY_KEY_SECRET`
  );
  assert.equal(
    src.includes("process.env.RAZORPAY_WEBHOOK_SECRET"),
    false,
    `${rel} must never reference RAZORPAY_WEBHOOK_SECRET`
  );
  assert.equal(
    src.includes("@/lib/supabase/admin"),
    false,
    `${rel} must never import Supabase admin client`
  );
}

// 4. Verify legal template disclaimers exist on all policy pages
for (const policyRel of [
  "app/policies/page.tsx",
  "app/privacy-policy/page.tsx",
  "app/terms/page.tsx",
  "app/return-refund-policy/page.tsx",
]) {
  const src = fs.readFileSync(path.join(ROOT, policyRel), "utf8");
  assert.ok(
    src.includes("LegalTemplateNotice"),
    `${policyRel} must render LegalTemplateNotice`
  );
}

// 5. Verify Netlify config & Razorpay webhook raw body setup
const netlifyToml = fs.readFileSync(path.join(ROOT, "netlify.toml"), "utf8");
assert.ok(netlifyToml.includes("@netlify/plugin-nextjs"));
const webhookSrc = fs.readFileSync(
  path.join(ROOT, "app/api/webhooks/razorpay/route.ts"),
  "utf8"
);
assert.equal(webhookSrc.includes('"edge"'), false);
assert.ok(webhookSrc.includes("await request.text()"));

console.log(
  `PASS: verified ${checkedLinks} navigation links, ${allClientFiles.length} client components free of secrets, policy notices, and Netlify/webhook config.`
);
