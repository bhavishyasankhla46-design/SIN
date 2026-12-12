import type { CollectionKey, PromoBannerItem, Review } from "@/types";
import { DEMO_CATEGORIES } from "./categories";
import { EVERYDAY_PRODUCTS } from "./products-everyday";
import { LIFESTYLE_PRODUCTS } from "./products-lifestyle";

export { DEMO_CATEGORIES };

export const DEMO_PRODUCTS = [...LIFESTYLE_PRODUCTS, ...EVERYDAY_PRODUCTS];

export const SPECIAL_COLLECTIONS: {
  key: CollectionKey;
  label: string;
  description: string;
}[] = [
  {
    key: "new-arrivals",
    label: "New Arrivals",
    description:
      "Freshly curated silhouettes, objects, and everyday essentials just added to the archive.",
  },
  {
    key: "best-sellers",
    label: "Best Sellers",
    description:
      "Most-loved daily staples across apparel, acoustics, home, beauty, and wellness.",
  },
  {
    key: "trending-now",
    label: "Trending Now",
    description:
      "Pieces capturing attention across Mumbai, Bengaluru, and New Delhi.",
  },
  {
    key: "exclusive-deals",
    label: "Exclusive Deals",
    description: "Limited-time savings on signature VELZORA pieces.",
  },
  {
    key: "premium-picks",
    label: "Premium Picks",
    description:
      "Heirloom-grade craftsmanship in natural stone, silk, titanium, and full-grain leather.",
  },
];

export const PROMO_BANNERS: PromoBannerItem[] = [
  {
    id: "promo-atelier",
    eyebrow: "Limited Season Offer · Demo",
    title: "Up to 25% Off Signature Wardrobe & Leather Carry",
    description:
      "Thoughtfully tailored natural fibres and full-grain accessories crafted for enduring utility.",
    ctaLabel: "Shop Exclusive Deals",
    ctaHref: "/shop?collection=exclusive-deals",
    image: "/images/products/leather-tote.jpg",
    imageAlt: "Charcoal pebbled leather tote against warm limestone backdrop",
    theme: "dark",
  },
  {
    id: "promo-living",
    eyebrow: "Curated Spaces · Demo",
    title: "Complimentary Shipping Across India Above ₹2,999",
    description:
      "Elevate your everyday environment with honed travertine objects, acoustic audio, and kitchen essentials.",
    ctaLabel: "Explore Home & Kitchen",
    ctaHref: "/category/home-kitchen",
    image: "/images/categories/home-living.jpg",
    imageAlt: "Minimal ceramic vessel and woven throw on warm oak console",
    theme: "light",
  },
];

export const DEMO_REVIEWS: Review[] = [
  {
    id: "demo-rev-1",
    productId: "demo-fash-2",
    productName: "Cashmere-Blend Trench Coat",
    authorName: "Ananya S.",
    city: "Mumbai",
    rating: 5,
    comment:
      "Sample review layout: The drape and warm neutral tone pair effortlessly from morning meetings to evening dinners.",
    dateLabel: "Demo Review · Sample",
    isDemo: true,
  },
  {
    id: "demo-rev-2",
    productId: "demo-elec-4",
    productName: "Atelier ANC Wireless Headphones",
    authorName: "Rohan K.",
    city: "Bengaluru",
    rating: 5,
    comment:
      "Sample review layout: Matte charcoal finish feels refined on the desk, with crisp vocal clarity during calls.",
    dateLabel: "Demo Review · Sample",
    isDemo: true,
  },
  {
    id: "demo-rev-3",
    productId: "demo-home-4",
    productName: "Sculpted Travertine Table Lamp",
    authorName: "Meera V.",
    city: "New Delhi",
    rating: 4.5,
    comment:
      "Sample review layout: Warm ambient glow in the evening and tactile stone grain that anchors the living room.",
    dateLabel: "Demo Review · Sample",
    isDemo: true,
  },
];
