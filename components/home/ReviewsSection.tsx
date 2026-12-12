import { CatalogUnavailableState } from "@/components/product";
import { Badge, Rating } from "@/components/ui";
import { getFeaturedReviews } from "@/lib/repositories";
import { safeCatalogQuery } from "@/lib/repositories/safeQueries";

export async function ReviewsSection() {
  const result = await safeCatalogQuery(() => getFeaturedReviews(3));

  return (
    <section
      aria-labelledby="demo-reviews-heading"
      className="border-t border-beige/70 bg-warm-white py-16 sm:py-20"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="mb-8 flex flex-col gap-3 sm:mb-10 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
                Community Impressions
              </p>
              <Badge variant="demo" size="md">
                Demo Reviews
              </Badge>
            </div>
            <h2
              id="demo-reviews-heading"
              className="mt-1.5 font-display text-3xl font-medium tracking-tight text-charcoal sm:text-4xl"
            >
              Demo Reviews
            </h2>
          </div>

          <p className="max-w-md text-xs leading-relaxed text-muted-brown">
            Demo reviews shown below are sample placeholders for storefront
            layout preview only — verified customer reviews will appear once live
            orders launch.
          </p>
        </div>

        {!result.ok ? (
          <CatalogUnavailableState
            compact
            message={result.error.message}
            missingVars={result.error.missingVars}
          />
        ) : result.data.length === 0 ? (
          <div className="rounded-card border border-beige bg-pure-white p-8 text-center text-sm text-muted-brown">
            No demo reviews seeded yet.
          </div>
        ) : (
          <div className="grid gap-5 md:grid-cols-3">
            {result.data.map((review) => (
              <article
                key={review.id}
                className="flex flex-col justify-between gap-5 rounded-card border border-beige bg-pure-white p-6"
              >
                <div className="flex flex-col gap-3">
                  <div className="flex items-center justify-between gap-2">
                    <Rating value={review.rating} showValue={false} size="sm" />
                    <Badge variant="demo" size="sm">
                      {review.dateLabel}
                    </Badge>
                  </div>

                  <p className="font-display text-xl italic leading-relaxed text-charcoal">
                    “{review.comment}”
                  </p>
                </div>

                <div className="flex items-center justify-between border-t border-beige/70 pt-4 text-xs">
                  <div>
                    <p className="font-medium text-charcoal">
                      {review.authorName} · {review.city}
                    </p>
                    <p className="text-muted-brown">{review.productName}</p>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
