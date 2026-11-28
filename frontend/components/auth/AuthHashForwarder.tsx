"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

/**
 * Forwards Supabase implicit-flow auth hashes (e.g., #access_token=...) or
 * ?code= params that landed on /intro back to /auth/callback.
 */
export function AuthHashForwarder() {
  const router = useRouter();

  useEffect(() => {
    const hash = window.location.hash || "";
    const search = window.location.search || "";
    if (
      hash.includes("access_token=") ||
      hash.includes("error=") ||
      search.includes("code=") ||
      search.includes("token_hash=")
    ) {
      router.replace(`/auth/callback${search}${hash}`);
    }
  }, [router]);

  return null;
}
