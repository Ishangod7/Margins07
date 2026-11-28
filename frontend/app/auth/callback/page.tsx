"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { createClient } from "@/lib/supabase/client";
import { API_URL } from "@/lib/api";
import styles from "../../(auth)/auth.module.css";

type OtpVerifyType = "signup" | "magiclink" | "email" | "recovery" | "invite" | "email_change";

const ALLOWED_TYPES: ReadonlySet<string> = new Set([
  "signup",
  "magiclink",
  "email",
  "recovery",
  "invite",
  "email_change",
]);

function AuthCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const startedRef = useRef(false);

  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = useState("Confirming your email address...");

  useEffect(() => {
    document.title = "Verifying Email — Margins";
    if (startedRef.current) return;
    startedRef.current = true;

    async function completeVerification() {
      const supabase = createClient();

      const rawHash = typeof window !== "undefined" ? window.location.hash.replace(/^#/, "") : "";
      const hashParams = new URLSearchParams(rawHash);

      const errParam =
        searchParams.get("error_description") ||
        searchParams.get("error") ||
        hashParams.get("error_description") ||
        hashParams.get("error");

      if (errParam) {
        setStatus("error");
        setMessage(
          "This verification link has expired or was already used. Request a fresh verification email below."
        );
        return;
      }

      const tokenHash = searchParams.get("token_hash");
      const rawType = searchParams.get("type") || "signup";
      const otpType: OtpVerifyType = ALLOWED_TYPES.has(rawType)
        ? (rawType as OtpVerifyType)
        : "signup";
      const code = searchParams.get("code");
      const accessToken = hashParams.get("access_token");
      const refreshToken = hashParams.get("refresh_token");

      if (tokenHash) {
        let res = await supabase.auth.verifyOtp({
          token_hash: tokenHash,
          type: otpType,
        });
        if (res.error && otpType === "signup") {
          const fallback = await supabase.auth.verifyOtp({
            token_hash: tokenHash,
            type: "email",
          });
          if (!fallback.error) res = fallback;
        }

        if (res.error) {
          setStatus("error");
          setMessage(
            "Verification link is invalid or expired. Request a new verification email to continue."
          );
          return;
        }
      } else if (code) {
        const { error } = await supabase.auth.exchangeCodeForSession(code);
        if (error) {
          setStatus("error");
          setMessage(
            "Verification link could not be confirmed in this browser. If you opened it on another device, try logging in or enter the code from your email."
          );
          return;
        }
      } else if (accessToken && refreshToken) {
        const { error } = await supabase.auth.setSession({
          access_token: accessToken,
          refresh_token: refreshToken,
        });
        if (error) {
          setStatus("error");
          setMessage("Could not verify your session from this link. Please try logging in.");
          return;
        }
      }

      const { data: sessionData } = await supabase.auth.getSession();
      const session = sessionData?.session;

      if (session?.user?.email_confirmed_at && session.access_token) {
        await fetch(`${API_URL}/me`, {
          headers: { Authorization: `Bearer ${session.access_token}` },
        }).catch(() => null);

        setStatus("success");
        setMessage("Email verified! Taking you to your study desk...");
        router.replace("/notices");
        router.refresh();
        return;
      }

      const { data: userData } = await supabase.auth.getUser().catch(() => ({ data: { user: null } }));
      if (userData?.user?.email_confirmed_at) {
        setStatus("success");
        setMessage("Email verified! Redirecting to log in...");
        router.replace("/login?verified=1");
        return;
      }

      setStatus("error");
      setMessage(
        "No valid verification token was found in this link. Please log in or request a new verification email."
      );
    }

    completeVerification();
  }, [router, searchParams]);

  return (
    <main className={styles.page}>
      <div className={styles.card}>
        <div className={styles.topBar}>
          <Link href="/intro" className={styles.brandLink}>
            <span className={styles.wordmarkM}>M</span>argins
          </Link>
          <span className={styles.tag}>VERIFICATION</span>
        </div>

        <h1 className={styles.title}>
          {status === "loading"
            ? "checking link..."
            : status === "success"
              ? "you're verified!"
              : "link didn't work"}
        </h1>

        <p className={styles.sub}>{message}</p>

        {status === "error" && (
          <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
            <Link
              href="/verify-email"
              className={styles.button}
              style={{ textAlign: "center", textDecoration: "none", display: "block" }}
            >
              enter code or resend email →
            </Link>
            <Link
              href="/login"
              className={styles.secondaryBtn}
              style={{ textAlign: "center", textDecoration: "none", display: "block" }}
            >
              try logging in →
            </Link>
          </div>
        )}
      </div>
    </main>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <main className={styles.page}>
          <div className={styles.card}>
            <h1 className={styles.title}>checking link...</h1>
            <p className={styles.sub}>Confirming your email address...</p>
          </div>
        </main>
      }
    >
      <AuthCallbackContent />
    </Suspense>
  );
}
