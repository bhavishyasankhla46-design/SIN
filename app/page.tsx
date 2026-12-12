import * as React from "react";
import type { Metadata } from "next";
import {
  CategorySection,
  HeroSection,
  NewsletterSection,
  PromoBannersSection,
  ReviewsSection,
  SpecialCollectionsSection,
  TrendingSection,
} from "@/components/home";
import { SkeletonProductCard } from "@/components/ui";
import { SITE_CONFIG } from "@/data/site";

export const metadata: Metadata = {
  title: `${SITE_CONFIG.name} — ${SITE_CONFIG.tagline}`,
  description: SITE_CONFIG.description,
};

function SectionCardsFallback() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
        <SkeletonProductCard />
        <SkeletonProductCard />
        <SkeletonProductCard />
        <SkeletonProductCard />
      </div>
    </div>
  );
}

export default function HomePage() {
  return (
    <main className="flex flex-col">
      <HeroSection />
      <React.Suspense fallback={<SectionCardsFallback />}>
        <CategorySection />
      </React.Suspense>
      <React.Suspense fallback={<SectionCardsFallback />}>
        <TrendingSection />
      </React.Suspense>
      <React.Suspense fallback={<SectionCardsFallback />}>
        <SpecialCollectionsSection />
      </React.Suspense>
      <React.Suspense fallback={<SectionCardsFallback />}>
        <PromoBannersSection />
      </React.Suspense>
      <React.Suspense fallback={<SectionCardsFallback />}>
        <ReviewsSection />
      </React.Suspense>
      <NewsletterSection />
    </main>
  );
}
