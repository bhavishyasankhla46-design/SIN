import type {
  CategorySlug,
  CollectionKey,
  Product,
  ProductImage,
  ProductSpecification,
  ProductVariant,
} from "@/types";

export interface ProductSeedInput {
  id: string;
  slug: string;
  name: string;
  brand: string;
  categorySlug: CategorySlug;
  categoryName: string;
  subcategorySlug: string;
  subcategoryName: string;
  price: number;
  originalPrice?: number | null;
  rating: number;
  reviewCount: number;
  image: string;
  imageAlt: string;
  galleryImages?: ProductImage[];
  badge?: string;
  collections: CollectionKey[];
  isTrending?: boolean;
  shortDescription: string;
  description: string;
  specifications: ProductSpecification[];
  variants: Omit<ProductVariant, "id">[];
}

const DEPARTMENT_COMPANION_IMAGE: Record<CategorySlug, { url: string; alt: string }> = {
  fashion: {
    url: "/images/editorial/hero.jpg",
    alt: "VELZORA editorial styling in natural daylight",
  },
  electronics: {
    url: "/images/categories/electronics.jpg",
    alt: "Matte charcoal studio hardware finish",
  },
  "home-kitchen": {
    url: "/images/categories/home-living.jpg",
    alt: "Warm travertine and ceramic home styling",
  },
  beauty: {
    url: "/images/categories/beauty.jpg",
    alt: "Apothecary frosted glass bottle styling on limestone",
  },
  "grocery-essentials": {
    url: "/images/categories/grocery-essentials.svg",
    alt: "Artisanal pantry apothecary styling",
  },
  "sports-fitness": {
    url: "/images/categories/sports-fitness.svg",
    alt: "Studio movement equipment styling",
  },
  "books-stationery": {
    url: "/images/categories/books-stationery.svg",
    alt: "Editorial desk and monograph styling",
  },
  "toys-baby": {
    url: "/images/categories/toys-baby.svg",
    alt: "Natural timber and linen nursery styling",
  },
  jewellery: {
    url: "/images/categories/jewellery.svg",
    alt: "Demi-fine jewellery on travertine plinth",
  },
  automotive: {
    url: "/images/categories/automotive.svg",
    alt: "Minimalist automotive touring finish",
  },
  "health-wellness": {
    url: "/images/categories/health-wellness.svg",
    alt: "Holistic daily wellness apothecary display",
  },
  "pet-supplies": {
    url: "/images/categories/pet-supplies.svg",
    alt: "Linen pet bed and stoneware dining styling",
  },
};

export function buildDemoProduct(input: ProductSeedInput): Product {
  const variants: ProductVariant[] = input.variants.map((variant, idx) => ({
    id: `${input.id}-var-${idx + 1}`,
    ...variant,
  }));

  const totalStock = variants.reduce((sum, v) => sum + v.stock, 0);

  const companion = DEPARTMENT_COMPANION_IMAGE[input.categorySlug];
  const defaultGallery: ProductImage[] = [
    {
      url: input.image,
      alt: input.imageAlt,
      width: 600,
      height: 800,
    },
    ...(companion.url !== input.image
      ? [
          {
            url: companion.url,
            alt: `${input.name} — ${companion.alt}`,
            width: 600,
            height: 800,
          },
        ]
      : []),
    {
      url: "/images/editorial/hero.jpg",
      alt: `${input.name} — architectural studio context`,
      width: 800,
      height: 600,
    },
  ];

  // Deduplicate gallery URLs while preserving order
  const seen = new Set<string>();
  const images = (input.galleryImages ?? defaultGallery).filter((img) => {
    if (seen.has(img.url)) return false;
    seen.add(img.url);
    return true;
  });

  return {
    id: input.id,
    slug: input.slug,
    name: input.name,
    brand: input.brand,
    categorySlug: input.categorySlug,
    categoryName: input.categoryName,
    subcategorySlug: input.subcategorySlug,
    subcategoryName: input.subcategoryName,
    price: input.price,
    originalPrice: input.originalPrice ?? null,
    rating: input.rating,
    reviewCount: input.reviewCount,
    images,
    image: input.image,
    imageAlt: input.imageAlt,
    shortDescription: input.shortDescription,
    description: input.description,
    specifications: input.specifications,
    variants,
    stock: totalStock,
    inStock: totalStock > 0,
    badge: input.badge,
    collections: input.collections,
    isTrending: input.isTrending ?? false,
    isDemo: true,
  };
}
