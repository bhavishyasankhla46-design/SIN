"use client";

import * as React from "react";
import { Badge, Button, Input, Rating, useToast } from "@/components/ui";
import type { Review } from "@/types";

export interface ProductReviewsSectionProps {
  productId: string;
  productName: string;
  averageRating: number;
  reviewCount: number;
  initialReviews: Review[];
}

export function ProductReviewsSection({
  productId,
  productName,
  averageRating,
  reviewCount,
  initialReviews,
}: ProductReviewsSectionProps) {
  const { toast } = useToast();
  const [reviews, setReviews] = React.useState<Review[]>(initialReviews);
  const [showForm, setShowForm] = React.useState(false);

  const [authorName, setAuthorName] = React.useState("");
  const [city, setCity] = React.useState("");
  const [rating, setRating] = React.useState(5);
  const [comment, setComment] = React.useState("");
  const [error, setError] = React.useState("");

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!authorName.trim() || !comment.trim()) {
      setError("Please enter your name and review comment.");
      return;
    }
    if (comment.trim().length < 10) {
      setError("Please share at least 10 characters in your review.");
      return;
    }

    const previewReview: Review = {
      id: `local-demo-rev-${Date.now()}`,
      productId,
      productName,
      authorName: authorName.trim(),
      city: city.trim() || "India",
      rating,
      comment: comment.trim(),
      dateLabel: "Demo Preview · Just now",
      isDemo: true,
    };

    setReviews((prev) => [previewReview, ...prev]);
    setAuthorName("");
    setCity("");
    setRating(5);
    setComment("");
    setError("");
    setShowForm(false);

    toast({
      variant: "info",
      title: "Demo review preview added",
      description:
        "Shown locally for preview only; live verified reviews connect with Supabase.",
    });
  };

  return (
    <section
      aria-labelledby="pdp-reviews-heading"
      className="mt-16 border-t border-beige pt-12"
    >
      <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
              Customer Impressions
            </p>
            <Badge variant="demo" size="md">
              Demo Reviews
            </Badge>
          </div>
          <h2
            id="pdp-reviews-heading"
            className="mt-1.5 font-display text-2xl font-medium text-charcoal sm:text-3xl"
          >
            Reviews for {productName}
          </h2>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <Rating value={averageRating} reviewCount={reviewCount} size="md" />
            <span className="text-xs text-muted-brown">
              Sample reviews below are labeled Demo and are not verified
              purchases.
            </span>
          </div>
        </div>

        <Button
          variant="secondary"
          size="sm"
          onClick={() => setShowForm((prev) => !prev)}
        >
          {showForm ? "Cancel" : "Write Demo Preview Review"}
        </Button>
      </div>

      {showForm && (
        <form
          onSubmit={handleSubmit}
          noValidate
          className="mb-8 grid gap-4 rounded-card border border-beige bg-pure-white p-6 sm:grid-cols-2"
        >
          <div className="sm:col-span-2 flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-[0.12em] text-charcoal">
              New Review (Local Demo Preview)
            </p>
            <Badge variant="demo">Not persisted</Badge>
          </div>

          <Input
            label="Your Name"
            required
            value={authorName}
            onChange={(e) => {
              setAuthorName(e.target.value);
              if (error) setError("");
            }}
            placeholder="e.g. Aarav M."
          />

          <Input
            label="City"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="e.g. Mumbai"
          />

          <div className="sm:col-span-2 flex flex-col gap-1.5">
            <span className="text-xs font-medium uppercase tracking-[0.08em] text-charcoal">
              Rating
            </span>
            <Rating value={rating} onChange={setRating} size="lg" />
          </div>

          <div className="sm:col-span-2 flex flex-col gap-1.5">
            <label
              htmlFor="demo-review-comment"
              className="text-xs font-medium uppercase tracking-[0.08em] text-charcoal"
            >
              Review Comment *
            </label>
            <textarea
              id="demo-review-comment"
              rows={3}
              value={comment}
              onChange={(e) => {
                setComment(e.target.value);
                if (error) setError("");
              }}
              placeholder="Share your impression of fit, finish, or utility..."
              className="w-full rounded-editorial border border-beige bg-pure-white p-3 text-sm text-charcoal placeholder:text-muted-brown focus:border-charcoal focus:outline-none"
            />
          </div>

          {error && (
            <p role="alert" className="sm:col-span-2 text-xs text-error">
              {error}
            </p>
          )}

          <div className="sm:col-span-2 flex justify-end">
            <Button type="submit" variant="primary" size="sm">
              Preview Review
            </Button>
          </div>
        </form>
      )}

      <div className="grid gap-5 md:grid-cols-2">
        {reviews.map((review) => (
          <article
            key={review.id}
            className="flex flex-col justify-between gap-4 rounded-card border border-beige bg-pure-white p-5"
          >
            <div className="flex flex-col gap-2.5">
              <div className="flex items-center justify-between gap-2">
                <Rating value={review.rating} showValue={false} size="sm" />
                <Badge variant="demo" size="sm">
                  {review.dateLabel}
                </Badge>
              </div>
              <p className="font-display text-lg italic leading-relaxed text-charcoal">
                “{review.comment}”
              </p>
            </div>

            <div className="border-t border-beige/70 pt-3 text-xs text-muted-brown">
              <span className="font-medium text-charcoal">
                {review.authorName}
              </span>{" "}
              · {review.city}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
