import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Verify Email — Margins",
  description: "Verify your email address to complete Margins registration.",
  robots: {
    index: false,
    follow: false,
  },
};

export default function VerifyEmailLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
