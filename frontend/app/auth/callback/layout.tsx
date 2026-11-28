import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Verifying Email — Margins",
  description: "Completing your email verification for Margins.",
  robots: {
    index: false,
    follow: false,
  },
};

export default function AuthCallbackLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
