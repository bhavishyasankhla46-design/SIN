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

const { canRequestCancellation, canRequestReturn } = loadTsModule(
  "lib/orders/lifecycle.ts"
);
const { validateAdminImageUpload } = loadTsModule(
  "lib/security/uploadValidation.ts"
);

// 1. Order cancellation eligibility rules
assert.equal(canRequestCancellation("pending_payment", "none"), true);
assert.equal(canRequestCancellation("confirmed", "none"), true);
assert.equal(canRequestCancellation("processing", "none"), true);
assert.equal(canRequestCancellation("confirmed", "requested"), false);
assert.equal(canRequestCancellation("shipped", "none"), false);
assert.equal(canRequestCancellation("delivered", "none"), false);
assert.equal(canRequestCancellation("cancelled", "none"), false);

// 2. Return request window rules (7 days for delivered orders only)
const now = Date.UTC(2026, 11, 10, 12, 0, 0);
const twoDaysAgo = new Date(now - 2 * 24 * 60 * 60 * 1000).toISOString();
const nineDaysAgo = new Date(now - 9 * 24 * 60 * 60 * 1000).toISOString();

assert.equal(
  canRequestReturn("shipped", twoDaysAgo, [], now).allowed,
  false
);
assert.equal(
  canRequestReturn("delivered", twoDaysAgo, [], now).allowed,
  true
);
assert.equal(
  canRequestReturn("delivered", nineDaysAgo, [], now).allowed,
  false
);
assert.equal(
  canRequestReturn(
    "delivered",
    twoDaysAgo,
    [{ status: "requested" }],
    now
  ).allowed,
  false
);

// 3. Safe image upload validation (type, size, path traversal)
const validUpload = validateAdminImageUpload({
  mimeType: "image/webp",
  sizeBytes: 1024 * 300,
  originalName: "../../evil/../Banner Hero!!.webp",
  folder: "banners",
});
assert.equal(validUpload.ok, true);
assert.ok(validUpload.safePath.startsWith("banners/banner-hero-"));
assert.equal(validUpload.safePath.includes(".."), false);
assert.ok(validUpload.safePath.endsWith(".webp"));

assert.equal(
  validateAdminImageUpload({
    mimeType: "image/svg+xml",
    sizeBytes: 1024,
    originalName: "xss.svg",
  }).ok,
  false
);
assert.equal(
  validateAdminImageUpload({
    mimeType: "image/jpeg",
    sizeBytes: 6 * 1024 * 1024,
    originalName: "too-big.jpg",
  }).ok,
  false
);
assert.equal(
  validateAdminImageUpload({
    mimeType: "image/png",
    sizeBytes: 0,
    originalName: "empty.png",
  }).ok,
  false
);

// 4. Verify every admin page/layout/API route enforces requireAdminUser()
function walkFiles(dir) {
  const results = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) results.push(...walkFiles(full));
    else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
      results.push(full);
    }
  }
  return results;
}

const adminFiles = [
  ...walkFiles(path.join(ROOT, "app", "admin")),
  ...walkFiles(path.join(ROOT, "app", "api", "admin")),
];
assert.ok(adminFiles.length >= 10);

for (const absPath of adminFiles) {
  const content = fs.readFileSync(absPath, "utf8");
  assert.ok(
    content.includes("requireAdminUser(") || content.includes("guardAdminPage("),
    `${path.relative(ROOT, absPath)} must explicitly call requireAdminUser() or guardAdminPage()`
  );
}

// 5. Verify every exported server action in app/actions/admin.ts calls requireAdminUser()
const adminActionsSrc = fs.readFileSync(
  path.join(ROOT, "app", "actions", "admin.ts"),
  "utf8"
);
const exportedActions = [...adminActionsSrc.matchAll(/export async function (\w+)/g)];
assert.ok(exportedActions.length >= 10);
const actionBlocks = adminActionsSrc.split("export async function ").slice(1);
for (const block of actionBlocks) {
  const name = block.split("(")[0];
  assert.ok(
    block.includes("requireAdminUser()"),
    `Admin server action ${name} must call requireAdminUser()`
  );
}

// 6. Verify middleware proxy.ts protects /admin & /api/admin with role check
const proxySrc = fs.readFileSync(path.join(ROOT, "proxy.ts"), "utf8");
assert.ok(proxySrc.includes('"/admin"'));
assert.ok(proxySrc.includes('"/api/admin"'));
assert.ok(proxySrc.includes('profile?.role !== "admin"'));

// 7. Confirm no client admin/order components expose service-role key
const clientComponents = [
  ...walkFiles(path.join(ROOT, "components", "admin")),
  ...walkFiles(path.join(ROOT, "components", "orders")),
];
for (const absPath of clientComponents) {
  const content = fs.readFileSync(absPath, "utf8");
  assert.equal(content.includes("process.env.SUPABASE_SERVICE_ROLE_KEY"), false);
  assert.equal(content.includes("createSupabaseAdminClient"), false);
}

console.log(
  `PASS: verified ${adminFiles.length} admin routes, ${exportedActions.length} admin actions, lifecycle eligibility, and upload safety.`
);
