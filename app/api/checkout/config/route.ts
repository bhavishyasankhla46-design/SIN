import { NextResponse } from "next/server";
import { SHIPPING_METHODS } from "@/lib/config/commerce";
import { getCheckoutConfigSnapshot } from "@/lib/razorpay/env";

export async function GET() {
  const snapshot = getCheckoutConfigSnapshot();
  return NextResponse.json({
    ...snapshot,
    shippingMethods: SHIPPING_METHODS,
  });
}
