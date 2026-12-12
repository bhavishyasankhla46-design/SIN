import { NewsletterForm } from "@/components/layout";

export function NewsletterSection() {
  return (
    <section
      aria-labelledby="newsletter-heading"
      className="border-t border-beige bg-beige-soft/65 py-16 sm:py-20"
    >
      <div className="mx-auto max-w-3xl px-4 text-center sm:px-6 lg:px-8">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-brown">
          Private Dispatch
        </p>
        <h2
          id="newsletter-heading"
          className="mt-2 font-display text-3xl font-medium tracking-tight text-charcoal sm:text-4xl"
        >
          Stay Close to Every Release
        </h2>
        <p className="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-muted-brown sm:text-base">
          Be the first to hear about seasonal apparel drops, ceramic editions,
          and exclusive Indian launch privileges.
        </p>

        <div className="mx-auto mt-7 max-w-lg text-left">
          <NewsletterForm tone="light" idPrefix="home-newsletter" />
        </div>
      </div>
    </section>
  );
}
