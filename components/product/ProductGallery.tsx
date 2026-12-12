"use client";

import * as React from "react";
import Image from "next/image";
import { ChevronLeft, ChevronRight, ZoomIn } from "lucide-react";
import { Badge, Modal } from "@/components/ui";
import { cn } from "@/lib/utils";
import type { ProductImage } from "@/types";

export interface ProductGalleryProps {
  images: ProductImage[];
  productName: string;
  badge?: string;
}

export function ProductGallery({
  images,
  productName,
  badge,
}: ProductGalleryProps) {
  const [activeIndex, setActiveIndex] = React.useState(0);
  const [isZoomHover, setIsZoomHover] = React.useState(false);
  const [zoomOrigin, setZoomOrigin] = React.useState({ x: 50, y: 50 });
  const [isLightboxOpen, setIsLightboxOpen] = React.useState(false);

  const safeImages = images.length > 0 ? images : [];
  const activeImage = safeImages[activeIndex] ?? safeImages[0];

  const handleMouseMove = (event: React.MouseEvent<HTMLDivElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const x = Math.max(
      0,
      Math.min(100, ((event.clientX - rect.left) / rect.width) * 100)
    );
    const y = Math.max(
      0,
      Math.min(100, ((event.clientY - rect.top) / rect.height) * 100)
    );
    setZoomOrigin({ x, y });
  };

  if (!activeImage) return null;

  return (
    <div className="flex flex-col gap-3.5">
      {/* Main Image Stage with Hover Zoom + Tap Lightbox */}
      <div
        onMouseEnter={() => setIsZoomHover(true)}
        onMouseLeave={() => setIsZoomHover(false)}
        onMouseMove={handleMouseMove}
        onClick={() => setIsLightboxOpen(true)}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            setIsLightboxOpen(true);
          }
        }}
        aria-label={`Zoom ${productName} image`}
        className="group relative aspect-[3/4] w-full cursor-zoom-in overflow-hidden rounded-card border border-beige bg-beige-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-charcoal"
      >
        <Image
          src={activeImage.url}
          alt={activeImage.alt}
          fill
          priority
          sizes="(max-width: 1024px) 100vw, 50vw"
          style={
            isZoomHover
              ? {
                  transformOrigin: `${zoomOrigin.x}% ${zoomOrigin.y}%`,
                }
              : undefined
          }
          className={cn(
            "object-cover transition-transform duration-300 ease-out",
            isZoomHover && "md:scale-150"
          )}
        />

        <div className="pointer-events-none absolute left-4 top-4 flex flex-wrap items-center gap-2">
          {badge && <Badge variant="charcoal">{badge}</Badge>}
          <Badge variant="demo" className="bg-warm-white/90 backdrop-blur-xs">
            Demo Product
          </Badge>
        </div>

        <span className="pointer-events-none absolute bottom-4 right-4 inline-flex items-center gap-1.5 rounded-pill border border-beige bg-pure-white/90 px-3 py-1.5 text-[11px] font-medium uppercase tracking-[0.08em] text-charcoal backdrop-blur-xs transition-opacity md:opacity-0 md:group-hover:opacity-100">
          <ZoomIn className="h-3.5 w-3.5" aria-hidden="true" />
          Zoom
        </span>
      </div>

      {/* Thumbnail Strip */}
      {safeImages.length > 1 && (
        <div
          role="list"
          aria-label="Product gallery thumbnails"
          className="grid grid-cols-4 gap-2.5 sm:grid-cols-5"
        >
          {safeImages.map((img, idx) => {
            const isSelected = idx === activeIndex;
            return (
              <button
                key={`${img.url}-${idx}`}
                type="button"
                onClick={() => setActiveIndex(idx)}
                aria-label={`View image ${idx + 1} of ${safeImages.length}`}
                aria-current={isSelected ? "true" : undefined}
                className={cn(
                  "relative aspect-[3/4] cursor-pointer overflow-hidden rounded-editorial border bg-beige-soft transition-all",
                  isSelected
                    ? "border-charcoal ring-1 ring-charcoal"
                    : "border-beige opacity-75 hover:opacity-100"
                )}
              >
                <Image
                  src={img.url}
                  alt={img.alt}
                  fill
                  sizes="120px"
                  className="object-cover"
                />
              </button>
            );
          })}
        </div>
      )}

      {/* Lightbox Modal for Mobile Tap / Desktop Click */}
      <Modal
        open={isLightboxOpen}
        onClose={() => setIsLightboxOpen(false)}
        title={productName}
        description={`Image ${activeIndex + 1} of ${safeImages.length}`}
        size="lg"
      >
        <div className="relative aspect-[3/4] w-full overflow-hidden rounded-editorial bg-beige-soft">
          <Image
            src={activeImage.url}
            alt={activeImage.alt}
            fill
            sizes="(max-width: 768px) 90vw, 640px"
            className="object-cover"
          />

          {safeImages.length > 1 && (
            <>
              <button
                type="button"
                onClick={() =>
                  setActiveIndex(
                    (prev) => (prev - 1 + safeImages.length) % safeImages.length
                  )
                }
                aria-label="Previous image"
                className="absolute left-3 top-1/2 -translate-y-1/2 inline-flex h-10 w-10 cursor-pointer items-center justify-center rounded-full border border-beige bg-pure-white/90 text-charcoal shadow-soft hover:bg-pure-white"
              >
                <ChevronLeft className="h-5 w-5" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={() =>
                  setActiveIndex((prev) => (prev + 1) % safeImages.length)
                }
                aria-label="Next image"
                className="absolute right-3 top-1/2 -translate-y-1/2 inline-flex h-10 w-10 cursor-pointer items-center justify-center rounded-full border border-beige bg-pure-white/90 text-charcoal shadow-soft hover:bg-pure-white"
              >
                <ChevronRight className="h-5 w-5" aria-hidden="true" />
              </button>
            </>
          )}
        </div>
      </Modal>
    </div>
  );
}
