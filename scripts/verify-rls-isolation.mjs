/**
 * VELZORA RLS Isolation Verification Script
 *
 * Demonstrates that with Row Level Security enabled:
 *   1. Customer B cannot read Customer A's profile or private addresses.
 *   2. Customer B cannot update or delete Customer A's addresses.
 *   3. Customer B cannot self-assign `role = 'admin'` on their own profile.
 *
 * Usage:
 *   Ensure .env.local has NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY,
 *   and SUPABASE_SERVICE_ROLE_KEY, and migrations 0001-0003 are applied.
 *   Run: npm run verify:rls
 */

import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import { createClient } from "@supabase/supabase-js";

function loadEnvLocal() {
  const envPath = path.join(process.cwd(), ".env.local");
  if (!fs.existsSync(envPath)) return;
  const content = fs.readFileSync(envPath, "utf8");
  for (const line of content.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eqIdx = trimmed.indexOf("=");
    if (eqIdx === -1) continue;
    const key = trimmed.slice(0, eqIdx).trim();
    const val = trimmed.slice(eqIdx + 1).trim().replace(/^["']|["']$/g, "");
    if (!process.env[key]) {
      process.env[key] = val;
    }
  }
}

loadEnvLocal();

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
const serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

if (
  !url ||
  !anonKey ||
  !serviceKey ||
  url.includes("your-project-ref") ||
  anonKey.includes("your-supabase-anon-key") ||
  serviceKey.includes("your-supabase-service-role-key")
) {
  console.error(
    "[verify:rls] Cannot run live RLS check: .env.local is missing real NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY, or SUPABASE_SERVICE_ROLE_KEY."
  );
  process.exit(1);
}

const admin = createClient(url, serviceKey, {
  auth: { autoRefreshToken: false, persistSession: false },
});

const runSuffix = `${Date.now()}`;
const emailA = `velzora-rls-a-${runSuffix}@example.com`;
const emailB = `velzora-rls-b-${runSuffix}@example.com`;
const password = `VelzoraTest!${runSuffix.slice(-4)}`;

let userAId = null;
let userBId = null;

async function main() {
  console.log("1. Provisioning two disposable test customers via admin client...");
  const resA = await admin.auth.admin.createUser({
    email: emailA,
    password,
    email_confirm: true,
    user_metadata: { full_name: "Customer A" },
  });
  assert.ifError(resA.error);
  userAId = resA.data.user.id;

  const resB = await admin.auth.admin.createUser({
    email: emailB,
    password,
    email_confirm: true,
    user_metadata: { full_name: "Customer B" },
  });
  assert.ifError(resB.error);
  userBId = resB.data.user.id;

  console.log("2. Signing in as Customer A and creating a private Indian address...");
  const clientA = createClient(url, anonKey, {
    auth: { autoRefreshToken: false, persistSession: false },
  });
  const signInA = await clientA.auth.signInWithPassword({
    email: emailA,
    password,
  });
  assert.ifError(signInA.error);

  const insertAddr = await clientA
    .from("addresses")
    .insert({
      user_id: userAId,
      label: "Home",
      full_name: "Customer A",
      phone: "9876543210",
      line1: "402 Heritage Towers, Kala Ghoda",
      city: "Mumbai",
      state: "Maharashtra",
      postal_code: "400001",
      country_code: "IN",
      is_default: true,
    })
    .select("id")
    .single();
  assert.ifError(insertAddr.error);
  const addrAId = insertAddr.data.id;

  console.log("3. Signing in as Customer B and attempting cross-customer reads/writes...");
  const clientB = createClient(url, anonKey, {
    auth: { autoRefreshToken: false, persistSession: false },
  });
  const signInB = await clientB.auth.signInWithPassword({
    email: emailB,
    password,
  });
  assert.ifError(signInB.error);

  // Check 1: Customer B cannot read Customer A's address
  const readAddrA = await clientB
    .from("addresses")
    .select("*")
    .eq("id", addrAId);
  assert.ifError(readAddrA.error);
  assert.equal(
    readAddrA.data.length,
    0,
    "RLS violation: Customer B read Customer A's address!"
  );

  // Check 2: Customer B cannot read Customer A's profile
  const readProfileA = await clientB
    .from("profiles")
    .select("*")
    .eq("id", userAId);
  assert.ifError(readProfileA.error);
  assert.equal(
    readProfileA.data.length,
    0,
    "RLS violation: Customer B read Customer A's profile!"
  );

  // Check 3: Customer B cannot update or delete Customer A's address
  const updateAddrA = await clientB
    .from("addresses")
    .update({ city: "Tampered" })
    .eq("id", addrAId)
    .select("id");
  assert.equal(
    updateAddrA.data?.length ?? 0,
    0,
    "RLS violation: Customer B updated Customer A's address!"
  );

  const deleteAddrA = await clientB
    .from("addresses")
    .delete()
    .eq("id", addrAId)
    .select("id");
  assert.equal(
    deleteAddrA.data?.length ?? 0,
    0,
    "RLS violation: Customer B deleted Customer A's address!"
  );

  // Check 4: Customer B cannot self-escalate role to admin
  const escalateRole = await clientB
    .from("profiles")
    .update({ role: "admin" })
    .eq("id", userBId);
  assert.ok(
    escalateRole.error,
    "Security violation: Customer B was able to self-assign admin role!"
  );

  console.log("PASS: All RLS isolation and role-escalation checks succeeded.");
}

main()
  .catch((err) => {
    console.error("FAIL:", err);
    process.exitCode = 1;
  })
  .finally(async () => {
    if (userAId) await admin.auth.admin.deleteUser(userAId);
    if (userBId) await admin.auth.admin.deleteUser(userBId);
    console.log("Cleaned up disposable test users.");
  });
