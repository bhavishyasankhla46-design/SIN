import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Saved Wishlist",
  description:
    "View products saved to your VELZORA wishlist and move items straight into your shopping bag.",
};

export default function WishlistLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
