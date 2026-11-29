"use client";

import { Suspense, useState, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { createClient } from "@/lib/supabase/client";
import Link from "next/link";
import styles from "../auth.module.css";

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const verifiedFlag = searchParams.get("verified") === "1";
  const expiredFlag = searchParams.get("expired") === "1";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unverifiedEmail, setUnverifiedEmail] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    document.title = "Log In — Margins";
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setUnverifiedEmail(null);
    setLoading(true);

    const emailClean = email.trim().toLowerCase();
    const supabase = createClient();
    const { data, error: authErr } = await supabase.auth.signInWithPassword({
      email: emailClean,
      password,
    });

    if (authErr) {
      setLoading(false);
      if (authErr.message.toLowerCase().includes("confirm")) {
        setUnverifiedEmail(emailClean);
        setError("Your email is not verified yet. Please verify it before logging in.");
        return;
      }
      // Generic error message for security so as not to disclose email existence
      setError("Invalid email or password. Please verify your credentials or ask your CR.");
      return;
    }

    if (data.user && !data.user.email_confirmed_at) {
      await supabase.auth.signOut();
      setLoading(false);
      setUnverifiedEmail(emailClean);
      setError("Please verify your email address before accessing your study desk.");
      return;
    }

    setLoading(false);
    router.push("/notices");
    router.refresh();
  }

  return (
    <main className={styles.page}>
      <div className={styles.card}>
        <div className={styles.topBar}>
          <Link href="/intro" className={styles.brandLink}>
            <span className={styles.wordmarkM}>M</span>argins
          </Link>
          <span className={styles.tag}>DIV A · TCET</span>
        </div>
        <h1 className={styles.title}>welcome back</h1>
        <p className={styles.sub}>log in to your campus desk</p>

        {verifiedFlag && (
          <div className={styles.successBanner} role="status">
            Email verified! Log in below to open your study desk.
          </div>
        )}

        {expiredFlag && !verifiedFlag && (
          <div className={styles.infoBanner} role="status">
            Your session expired. Please log in again to continue.
          </div>
        )}

        <form onSubmit={handleSubmit} className={styles.form}>
          <div className={styles.fieldGroup}>
            <label htmlFor="login-email" className={styles.label}>
              email address
            </label>
            <input
              id="login-email"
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
            <label htmlFor="login-password" className={styles.label}>
              password
            </label>
            <div className={styles.passWrap}>
              <input
                id="login-password"
                className={`${styles.input} ${styles.passInput}`}
                type={showPassword ? "text" : "password"}
                placeholder="your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
              />
              <button
                type="button"
                className={styles.passToggle}
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                aria-pressed={showPassword}
              >
                {showPassword ? (
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M17.94 17.94A10.94 10.94 0 0 1 12 20c-7 0-11-8-11-8a20.3 20.3 0 0 1 5.06-5.94M9.9 4.24A10.4 10.4 0 0 1 12 4c7 0 11 8 11 8a20.5 20.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
                    <line x1="1" y1="1" x2="23" y2="23" />
                  </svg>
                ) : (
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                )}
              </button>
            </div>
          </div>

          {unverifiedEmail && (
            <div className={styles.warnBox} role="alert">
              <span>{error}</span>
              <Link
                href={`/verify-email?email=${encodeURIComponent(unverifiedEmail)}`}
                className={styles.linkHighlight}
                style={{ alignSelf: "flex-start" }}
              >
                Verify email or resend confirmation link →
              </Link>
            </div>
          )}

          {error && !unverifiedEmail && <p className={styles.error} role="alert">{error}</p>}

          <button className={styles.button} disabled={loading} type="submit">
            {loading ? "logging in..." : "log in to margins →"}
          </button>
        </form>

        <div style={{ marginTop: "12px", textAlign: "center" }}>
          <span style={{ fontSize: "11.5px", color: "var(--ink-soft)" }}>
            Forgot password? Ask your Class Representative (CR) for a reset link.
          </span>
        </div>

        <div className={styles.oauthDivider}>
          <span>or</span>
        </div>

        <button
          type="button"
          className={styles.googleBtn}
          onClick={async () => {
            setLoading(true);
            const supabase = createClient();
            await supabase.auth.signInWithOAuth({
              provider: "google",
              options: {
                redirectTo: `${typeof window !== "undefined" ? window.location.origin : ""}/auth/callback`,
              },
            });
          }}
          disabled={loading}
        >
          <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
            <path fill="#4285F4" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.6 29.2 35 24 35c-6.1 0-11-4.9-11-11s4.9-11 11-11c2.8 0 5.3 1 7.3 2.7l5.7-5.7C33.6 7.2 29.1 5 24 5 12.4 5 3 14.4 3 26s9.4 21 21 21c10.6 0 20-7.7 20-21 0-1.4-.1-2.7-.4-3.5z"/>
            <path fill="#34A853" d="M6.3 15.9l6.6 4.8C14.6 17 19 14 24 14c2.8 0 5.3 1 7.3 2.7l5.7-5.7C33.6 7.2 29.1 5 24 5 16.3 5 9.7 9.5 6.3 15.9z"/>
            <path fill="#FBBC05" d="M24 47c5.1 0 9.8-1.7 13.4-4.7l-6.2-5.2C29.4 38.6 26.8 39.5 24 39.5c-5.2 0-9.6-3.4-11.2-8.1l-6.5 5C9.6 43.1 16.3 47 24 47z"/>
            <path fill="#EA4335" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.3-2.3 4.3-4.3 5.6l6.2 5.2C40.9 36.1 45 31.5 45 26c0-1.4-.1-2.7-.4-3.5z"/>
          </svg>
          continue with Google
        </button>

        <div className={styles.linksWrap}>
          <p className={styles.switchText}>
            Don&apos;t have an account yet?{" "}
            <Link href="/signup" className={styles.linkHighlight}>
              Create an account →
            </Link>
          </p>
          <div className={styles.divider}>
            <span>or</span>
          </div>
          <Link href="/intro" className={styles.introLink}>
            New here? Read what Margins is for & guide →
          </Link>

          <div style={{ marginTop: "10px", fontSize: "11px", display: "flex", justifyContent: "center", gap: "12px" }}>
            <Link href="/privacy" style={{ color: "var(--ink-soft)", textDecoration: "underline" }}>
              Privacy Notice
            </Link>
            <span style={{ color: "var(--border)" }}>•</span>
            <Link href="/terms" style={{ color: "var(--ink-soft)", textDecoration: "underline" }}>
              Terms of Use
            </Link>
          </div>
        </div>
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <main className={styles.page}>
          <div className={styles.card}>
            <h1 className={styles.title}>welcome back</h1>
            <p className={styles.sub}>loading your desk...</p>
          </div>
        </main>
      }
    >
      <LoginForm />
    </Suspense>
  );
}
