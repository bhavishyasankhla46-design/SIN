import type { NavCategory } from "@/types";

export const HEADER_NAV_CATEGORIES: NavCategory[] = [
  {
    label: "Shop All",
    slug: "shop-all",
    href: "/shop",
    description:
      "Explore all 12 curated departments across fashion, technology, home, wellness, and everyday essentials.",
    columns: [
      {
        heading: "Departments",
        links: [
          { label: "Fashion", href: "/category/fashion" },
          { label: "Electronics", href: "/category/electronics" },
          { label: "Home & Kitchen", href: "/category/home-kitchen" },
          { label: "Beauty", href: "/category/beauty" },
          { label: "Grocery & Essentials", href: "/category/grocery-essentials" },
          { label: "Sports & Fitness", href: "/category/sports-fitness" },
        ],
      },
      {
        heading: "More Worlds",
        links: [
          { label: "Books & Stationery", href: "/category/books-stationery" },
          { label: "Toys & Baby", href: "/category/toys-baby" },
          { label: "Jewellery", href: "/category/jewellery" },
          { label: "Automotive", href: "/category/automotive" },
          { label: "Health & Wellness", href: "/category/health-wellness" },
          { label: "Pet Supplies", href: "/category/pet-supplies" },
        ],
      },
    ],
    featured: {
      title: "Explore All 12 Worlds",
      subtitle: "Browse full demo catalog",
      href: "/shop",
      image: "/images/editorial/hero.jpg",
      imageAlt: "Curated linen coat and travertine objects in warm sunlight",
    },
  },
  {
    label: "Men",
    slug: "men",
    href: "/category/fashion/men",
    description:
      "Breathable handloom linens, unstructured tailoring, footwear, watches, and leather carry.",
    columns: [
      {
        heading: "Men & Apparel",
        links: [
          { label: "Men's Apparel", href: "/category/fashion/men" },
          { label: "Ethnic Wear", href: "/category/fashion/ethnic" },
          { label: "Western Tailoring", href: "/category/fashion/western" },
          { label: "Kids Fashion", href: "/category/fashion/kids" },
        ],
      },
      {
        heading: "Footwear & Carry",
        links: [
          { label: "Shoes", href: "/category/fashion/shoes" },
          { label: "Watches", href: "/category/fashion/watches" },
          { label: "Bags", href: "/category/fashion/bags" },
          { label: "Accessories", href: "/category/fashion/accessories" },
        ],
      },
    ],
    featured: {
      title: "Relaxed Tailoring",
      subtitle: "Shop Men's Collection",
      href: "/category/fashion/men",
      image: "/images/categories/men.jpg",
      imageAlt: "Folded menswear linen blazers and knitwear on travertine",
    },
  },
  {
    label: "Women",
    slug: "women",
    href: "/category/fashion/women",
    description:
      "Fluid mulberry silk silhouettes, cashmere-blend coats, ethnic weaves, and demi-fine jewellery.",
    columns: [
      {
        heading: "Women & Fashion",
        links: [
          { label: "Women's Collection", href: "/category/fashion/women" },
          { label: "Ethnic Weaves", href: "/category/fashion/ethnic" },
          { label: "Western Silhouettes", href: "/category/fashion/western" },
          { label: "All Fashion", href: "/category/fashion" },
        ],
      },
      {
        heading: "Finishing Touches",
        links: [
          { label: "Bags & Totes", href: "/category/fashion/bags" },
          { label: "Accessories", href: "/category/fashion/accessories" },
          { label: "Jewellery", href: "/category/jewellery" },
          { label: "Watches", href: "/category/fashion/watches" },
        ],
      },
    ],
    featured: {
      title: "Fluid Ivory & Camel",
      subtitle: "Shop Women's Edit",
      href: "/category/fashion/women",
      image: "/images/categories/women.jpg",
      imageAlt: "Ivory silk slip dress and beige trench coat on wooden hanger",
    },
  },
  {
    label: "Electronics",
    slug: "electronics",
    href: "/category/electronics",
    description:
      "Precision smartphones, ultrabooks, tablets, ANC audio, wearables, cameras, and gaming.",
    columns: [
      {
        heading: "Computing & Mobile",
        links: [
          { label: "Smartphones", href: "/category/electronics/smartphones" },
          { label: "Laptops", href: "/category/electronics/laptops" },
          { label: "Tablets", href: "/category/electronics/tablets" },
          { label: "Cameras", href: "/category/electronics/cameras" },
        ],
      },
      {
        heading: "Audio & Wearables",
        links: [
          { label: "Headphones", href: "/category/electronics/headphones" },
          { label: "Smartwatches", href: "/category/electronics/smartwatches" },
          { label: "Gaming", href: "/category/electronics/gaming" },
        ],
      },
    ],
    featured: {
      title: "Studio Acoustics",
      subtitle: "Explore All Electronics",
      href: "/category/electronics",
      image: "/images/categories/electronics.jpg",
      imageAlt: "Matte charcoal wireless headphones and aluminum speaker",
    },
  },
  {
    label: "Home & Kitchen",
    slug: "home-kitchen",
    href: "/category/home-kitchen",
    description:
      "Solid teak furniture, precision kitchen brewers, travertine lighting, decor, bedding, and storage.",
    columns: [
      {
        heading: "Rooms & Lighting",
        links: [
          { label: "Furniture", href: "/category/home-kitchen/furniture" },
          { label: "Lighting", href: "/category/home-kitchen/lighting" },
          { label: "Decor", href: "/category/home-kitchen/decor" },
        ],
      },
      {
        heading: "Kitchen & Bedding",
        links: [
          { label: "Appliances", href: "/category/home-kitchen/appliances" },
          { label: "Bedding", href: "/category/home-kitchen/bedding" },
          { label: "Storage", href: "/category/home-kitchen/storage" },
        ],
      },
    ],
    featured: {
      title: "Warm Tactile Spaces",
      subtitle: "Shop Home & Kitchen",
      href: "/category/home-kitchen",
      image: "/images/categories/home-living.jpg",
      imageAlt: "Matte ceramic vase, linen throw, and travertine candle holder",
    },
  },
  {
    label: "Beauty",
    slug: "beauty",
    href: "/category/beauty",
    description:
      "Botanical skincare serums, mineral complexion tints, hair elixirs, fragrances, and grooming.",
    columns: [
      {
        heading: "Skin & Hair",
        links: [
          { label: "Skincare", href: "/category/beauty/skincare" },
          { label: "Makeup", href: "/category/beauty/makeup" },
          { label: "Haircare", href: "/category/beauty/haircare" },
        ],
      },
      {
        heading: "Scent & Care",
        links: [
          { label: "Fragrances", href: "/category/beauty/fragrances" },
          { label: "Grooming", href: "/category/beauty/grooming" },
          { label: "Health & Wellness", href: "/category/health-wellness" },
        ],
      },
    ],
    featured: {
      title: "Botanical Apothecary",
      subtitle: "Explore Beauty Rituals",
      href: "/category/beauty",
      image: "/images/categories/beauty.jpg",
      imageAlt: "Amber and frosted ivory serum bottles on beige limestone",
    },
  },
];

export const FOOTER_LINK_GROUPS = [
  {
    heading: "Company",
    links: [
      { label: "About Us", href: "/about" },
      { label: "Shop All", href: "/shop" },
      { label: "Editorial Craft", href: "/about#craft" },
      { label: "Careers", href: "/about#careers" },
    ],
  },
  {
    heading: "Customer Care",
    links: [
      { label: "Contact Us", href: "/contact" },
      { label: "FAQ", href: "/faq" },
      { label: "Track Order", href: "/orders" },
      { label: "Support Center", href: "/support" },
    ],
  },
  {
    heading: "Policies",
    links: [
      { label: "Privacy Policy", href: "/privacy-policy" },
      { label: "Terms & Conditions", href: "/terms" },
      { label: "Return & Refund Policy", href: "/return-refund-policy" },
      { label: "INR Pricing & GST", href: "/policies#gst" },
    ],
  },
] as const;

export const SOCIAL_LINKS = [
  { label: "Instagram", href: "https://www.instagram.com" },
  { label: "Pinterest", href: "https://www.pinterest.com" },
  { label: "YouTube", href: "https://www.youtube.com" },
  { label: "X", href: "https://x.com" },
] as const;
