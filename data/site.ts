export const SITE_CONFIG = {
  name: "VELZORA",
  tagline: "Everything You Love. All in One Place.",
  description:
    "VELZORA is a curated multi-category Indian luxury and lifestyle destination — fashion, home objects, beauty, and modern essentials.",
  currency: "INR" as const,
  currencySymbol: "₹",
  locale: "en-IN",
  copyrightYear: 2026,
} as const;

export const PALETTE_TOKENS = [
  {
    name: "Charcoal",
    token: "--color-charcoal",
    tailwind: "bg-charcoal / text-charcoal",
    hex: "#0B0908",
    usage: "Primary ink, primary CTAs, editorial contrast surfaces",
  },
  {
    name: "Warm White",
    token: "--color-warm-white",
    tailwind: "bg-warm-white / text-warm-white",
    hex: "#F7F5F1",
    usage: "Primary page canvas, editorial backdrop",
  },
  {
    name: "Beige",
    token: "--color-beige",
    tailwind: "bg-beige / border-beige",
    hex: "#D9D0C4",
    usage: "Soft tonal blocks, hairline borders, secondary fills",
  },
  {
    name: "Muted Brown",
    token: "--color-muted-brown",
    tailwind: "text-muted-brown / border-muted-brown",
    hex: "#8D857A",
    usage: "Secondary ink, metadata, captions, placeholders",
  },
  {
    name: "White",
    token: "--color-pure-white",
    tailwind: "bg-white / text-white",
    hex: "#FFFFFF",
    usage: "Elevated cards, inputs, drawers, modals",
  },
] as const;
