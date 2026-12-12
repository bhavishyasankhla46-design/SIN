export interface PincodeDeliveryEstimate {
  pincode: string;
  zoneLabel: string;
  minDays: number;
  maxDays: number;
  estimatedDateRange: string;
  codAvailable: boolean;
  freeShippingEligible: boolean;
  isDemoRule: true;
}

export interface PincodeRule {
  prefixes: string[];
  zoneLabel: string;
  minDays: number;
  maxDays: number;
  codAvailable: boolean;
}

/**
 * Configurable Indian PIN-code delivery rules.
 * Replace or extend via warehouse/courier API in production.
 */
export const DELIVERY_PINCODE_RULES: PincodeRule[] = [
  {
    prefixes: ["400", "560", "110", "500", "600", "700", "411", "380"],
    zoneLabel: "Metro Express Zone",
    minDays: 2,
    maxDays: 3,
    codAvailable: true,
  },
  {
    prefixes: ["1", "2", "3", "4", "5", "6"],
    zoneLabel: "Standard Pan-India Zone",
    minDays: 3,
    maxDays: 5,
    codAvailable: true,
  },
  {
    prefixes: ["7", "8"],
    zoneLabel: "East & North-East Zone",
    minDays: 5,
    maxDays: 7,
    codAvailable: true,
  },
  {
    prefixes: ["9"],
    zoneLabel: "Special Service Zone",
    minDays: 6,
    maxDays: 8,
    codAvailable: false,
  },
];

const INDIAN_PINCODE_REGEX = /^[1-9][0-9]{5}$/;

export function isValidIndianPincode(pincode: string): boolean {
  return INDIAN_PINCODE_REGEX.test(pincode.trim());
}

export function estimateDeliveryByPincode(
  rawPincode: string,
  itemPrice: number
): PincodeDeliveryEstimate | null {
  const pincode = rawPincode.trim();
  if (!isValidIndianPincode(pincode)) return null;

  const prefix3 = pincode.slice(0, 3);
  const prefix1 = pincode.slice(0, 1);

  const rule =
    DELIVERY_PINCODE_RULES.find((r) => r.prefixes.includes(prefix3)) ??
    DELIVERY_PINCODE_RULES.find((r) => r.prefixes.includes(prefix1)) ??
    DELIVERY_PINCODE_RULES[1];

  return {
    pincode,
    zoneLabel: rule.zoneLabel,
    minDays: rule.minDays,
    maxDays: rule.maxDays,
    estimatedDateRange: `${rule.minDays}–${rule.maxDays} business days`,
    codAvailable: rule.codAvailable,
    freeShippingEligible: itemPrice >= 2999,
    isDemoRule: true,
  };
}
