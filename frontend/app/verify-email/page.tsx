"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { createClient } from "@/lib/supabase/client";
import { API_URL } from "@/lib/api";
import styles from "../(auth)/auth.module.css";

function VerifyEmailContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialEmail = searchParams.get("email") ?? "";
  const isPendingRetry = searchParams.get("pending") === "1";

  const [email, setEmail] = useState(initialEmail);
  const [otpCode, setOtpCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(
    isPendingRetry
      ? "This email already has an unverified account. Enter your code or resend the email below."
      : null
  );
  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    document.title = "Verify Email — Margins";
  }, []);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setTimeout(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  async function handleVerifyOtp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setStatusMessage(null);

    const emailClean = email.trim().toLowerCase();
    const tokenClean = otpCode.trim();

    if (!emailClean || !emailClean.includes("@")) {
      setError("Please enter the email address you signed up with.");
      return;
    }
    if (tokenClean.length < 6) {
      setError("Please enter the full verification code from your email.");
      return;
    }

    setVerifying(true);
    const supabase = createClient();

    // Try signup confirmation OTP first; fallback to email/magiclink OTP if generated via resend
    let result = await supabase.auth.verifyOtp({
      email: emailClean,
      token: tokenClean,
      type: "signup",
    });

    if (result.error) {
      const fallback = await supabase.auth.verifyOtp({
        email: emailClean,
        token: tokenClean,
        type: "email",
      });
      if (!fallback.error) {
        result = fallback;
      }
    }

    if (result.error) {
      setVerifying(false);
      setError(
        "Invalid or expired verification code. Double-check the digits or request a new email below."
      );
      return;
    }

    if (result.data.session?.access_token) {
      // Trigger /me once so profile and membership provision immediately
      await fetch(`${API_URL}/me`, {
        headers: { Authorization: `Bearer ${result.data.session.access_token}` },
      }).catch(() => null);

      setVerifying(false);
      router.push("/notices");
      router.refresh();
      return;
    }

    setVerifying(false);
    router.push("/login?verified=1");
  }

  async function handleResend() {
    setError(null);
    setStatusMessage(null);

    const emailClean = email.trim().toLowerCase();
    if (!emailClean || !emailClean.includes("@")) {
      setError("Enter your email address above before requesting a new code.");
      return;
    }

    setResending(true);
    try {
      const res = await fetch(`${API_URL}/auth/resend-verification`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: emailClean }),
      });
      const body = await res.json().catch(() => ({}));
      setResending(false);

      if (!res.ok) {
        const d = body.detail;
        setError(typeof d === "string" ? d : "Could not resend verification email right now.");
        if (res.status === 429 && typeof d === "string") {
          const match = d.match(/wait (\d+) seconds/i);
          if (match) setCooldown(Number(match[1]));
        }
        return;
      }

      if (body.already_verified) {
        setStatusMessage("Your email is already verified! You can log in right now.");
        return;
      }

      setCooldown(60);
      setStatusMessage(
        body.message || "Verification email sent! Check your inbox and Spam/Junk folder."
      );
    } catch {
      setResending(false);
      setError("Couldn't reach the server to resend verification email.");
    }
  }

  return (
    <main className={styles.page}>
      <div className={styles.card}>
        <div className={styles.topBar}>
          <Link href="/intro" className={styles.brandLink}>
            <span className={styles.wordmarkM}>M</span>argins
          </Link>
          <span className={styles.tag}>EMAIL CHECK</span>
        </div>

        <h1 className={styles.title}>verify your email</h1>
        <p className={styles.sub}>
          Check your inbox (and Spam/Junk folder). Click the verification link in the email,
          or enter the verification code below.
        </p>

        {statusMessage && (
          <div className={styles.successBanner} role="status">
            {statusMessage}
          </div>
        )}

        <form onSubmit={handleVerifyOtp} className={styles.form}>
          <div className={styles.fieldGroup}>
            <label htmlFor="verify-email" className={styles.label}>
              email address
            </label>
            <input
              id="verify-email"
              className={styles.input}
              type="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </div>

          <div className={styles.fieldGroup}>
            <label htmlFor="verify-otp" className={styles.label}>
              6-digit verification code
            </label>
            <input
              id="verify-otp"
              className={`${styles.input} ${styles.otpInput}`}
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              placeholder="000000"
              maxLength={8}
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value.replace(/\s+/g, ""))}
              required
            />
            <span className={styles.hint}>
              If your email only contains a confirmation link, just click that link directly.
            </span>
          </div>

          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}

          <button className={styles.button} disabled={verifying} type="submit">
            {verifying ? "verifying code..." : "verify & open margins →"}
          </button>
        </form>

        <div style={{ marginTop: "12px" }}>
          <button
            type="button"
            className={styles.secondaryBtn}
            onClick={handleResend}
            disabled={resending || cooldown > 0}
          >
            {resending
              ? "sending verification email..."
              : cooldown > 0
                ? `resend verification email (${cooldown}s)`
                : "resend verification email"}
          </button>
        </div>

        <div className={styles.linksWrap}>
          <p className={styles.switchText}>
            Verified on another device?{" "}
            <Link href="/login" className={styles.linkHighlight}>
              Log in here →
            </Link>
          </p>
          <p className={styles.switchText}>
            Entered the wrong email?{" "}
            <Link href="/signup" className={styles.linkHighlight}>
              Back to signup →
            </Link>
          </p>
        </div>
      </div>
    </main>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense
      fallback={
        <main className={styles.page}>
          <div className={styles.card}>
            <h1 className={styles.title}>verify your email</h1>
            <p className={styles.sub}>loading verification desk...</p>
          </div>
        </main>
      }
    >
      <VerifyEmailContent />
    </Suspense>
  );
}
