"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { API_URL } from "@/lib/api";
import styles from "../auth.module.css";

export default function SignupPage() {
  const router = useRouter();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [consentPrivacy, setConsentPrivacy] = useState(false);
  const [consentTerms, setConsentTerms] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  useEffect(() => {
    document.title = "Join Division A — Margins";
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    // Affirmative consent checks under DPDP Act 2023
    if (!consentPrivacy) {
      setError("Please review and consent to the Privacy Notice under the DPDP Act to register.");
      return;
    }
    if (!consentTerms) {
      setError("Please review and agree to the Community Terms of Use to join.");
      return;
    }

    const emailTrim = email.trim().toLowerCase();
    if (!emailTrim.includes("@") || !emailTrim.includes(".")) {
      setError("Please enter a valid email address.");
      return;
    }

    setLoading(true);

    let res: Response;
    try {
      res = await fetch(`${API_URL}/auth/signup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: emailTrim,
          password,
          display_name: displayName.trim(),
          invite_code: inviteCode.trim().toUpperCase(),
          consent_privacy: consentPrivacy,
          consent_terms: consentTerms,
        }),
      });
    } catch {
      setError("Couldn't reach the server. Please try again in a moment.");
      setLoading(false);
      return;
    }
    const body = await res.json().catch(() => ({}));
    setLoading(false);

    if (!res.ok) {
      const d = body.detail;
      setError(typeof d === "string" ? d : "Please check your details (password needs 8+ characters).");
      return;
    }

    const params = new URLSearchParams({ email: emailTrim });
    if (body.already_registered_unverified) {
      params.set("pending", "1");
    }
    router.push(`/verify-email?${params.toString()}`);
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
        <h1 className={styles.title}>join division a</h1>
        <p className={styles.sub}>
          Batch 2026–30 desk · You will need the active invite code from your Class Representative (CR).
        </p>

        <form onSubmit={handleSubmit} className={styles.form}>
          <div className={styles.fieldGroup}>
            <label htmlFor="signup-name" className={styles.label}>
              full name
            </label>
            <input
              id="signup-name"
              className={styles.input}
              placeholder="e.g. Ishan Gupta"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              required
              autoComplete="name"
            />
          </div>

          <div className={styles.fieldGroup}>
            <label htmlFor="signup-email" className={styles.label}>
              email address
            </label>
            <input
              id="signup-email"
              className={styles.input}
              type="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
            <span className={styles.hint}>Any valid email works (verification required)</span>
          </div>

          <div className={styles.fieldGroup}>
            <label htmlFor="signup-password" className={styles.label}>
              password
            </label>
            <div className={styles.passWrap}>
              <input
                id="signup-password"
                className={`${styles.input} ${styles.passInput}`}
                type={showPassword ? "text" : "password"}
                placeholder="at least 8 characters"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
                autoComplete="new-password"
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

          <div className={styles.fieldGroup}>
            <label htmlFor="signup-code" className={styles.label}>
              division invite code
            </label>
            <input
              id="signup-code"
              className={styles.input}
              placeholder="obtained from your CR"
              value={inviteCode}
              onChange={(e) => setInviteCode(e.target.value.toUpperCase())}
              required
              autoCapitalize="characters"
            />
            <span className={styles.hint}>Ask your Class Representative (CR) for the current code</span>
          </div>

          {/* Consent Checkboxes (DPDP Act 2023 Compliant) */}
          <div className={styles.consentSection}>
            <label className={styles.checkboxRow}>
              <input
                type="checkbox"
                className={styles.checkbox}
                checked={consentTerms}
                onChange={(e) => setConsentTerms(e.target.checked)}
                required
              />
              <span className={styles.checkboxLabel}>
                I agree to the{" "}
                <Link href="/terms" target="_blank" className={styles.checkboxLink}>
                  Terms of Use
                </Link>{" "}
                and acknowledge Margins is an independent, student-built hub.
              </span>
            </label>

            <label className={styles.checkboxRow}>
              <input
                type="checkbox"
                className={styles.checkbox}
                checked={consentPrivacy}
                onChange={(e) => setConsentPrivacy(e.target.checked)}
                required
              />
              <span className={styles.checkboxLabel}>
                I give explicit consent to data collection as described in the{" "}
                <Link href="/privacy" target="_blank" className={styles.checkboxLink}>
                  Privacy Notice
                </Link>{" "}
                under India&apos;s DPDP Act 2023.
              </span>
            </label>
          </div>

          {error && <p className={styles.error} role="alert">{error}</p>}

          <button className={styles.button} disabled={loading} type="submit">
            {loading ? "sending verification email..." : "create account & verify email →"}
          </button>
        </form>

        <div className={styles.oauthDivider}>
          <span>or</span>
        </div>

        <button
          type="button"
          className={styles.googleBtn}
          onClick={async () => {
            const { createClient } = await import("@/lib/supabase/client");
            const supabase = createClient();
            await supabase.auth.signInWithOAuth({
              provider: "google",
              options: {
                redirectTo: `${typeof window !== "undefined" ? window.location.origin : ""}/auth/callback`,
              },
            });
          }}
        >
          <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
            <path fill="#4285F4" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.6 29.2 35 24 35c-6.1 0-11-4.9-11-11s4.9-11 11-11c2.8 0 5.3 1 7.3 2.7l5.7-5.7C33.6 7.2 29.1 5 24 5 12.4 5 3 14.4 3 26s9.4 21 21 21c10.6 0 20-7.7 20-21 0-1.4-.1-2.7-.4-3.5z"/>
            <path fill="#34A853" d="M6.3 15.9l6.6 4.8C14.6 17 19 14 24 14c2.8 0 5.3 1 7.3 2.7l5.7-5.7C33.6 7.2 29.1 5 24 5 16.3 5 9.7 9.5 6.3 15.9z"/>
            <path fill="#FBBC05" d="M24 47c5.1 0 9.8-1.7 13.4-4.7l-6.2-5.2C29.4 38.6 26.8 39.5 24 39.5c-5.2 0-9.6-3.4-11.2-8.1l-6.5 5C9.6 43.1 16.3 47 24 47z"/>
            <path fill="#EA4335" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.3-2.3 4.3-4.3 5.6l6.2 5.2C40.9 36.1 45 31.5 45 26c0-1.4-.1-2.7-.4-3.5z"/>
          </svg>
          sign up with Google instead
        </button>

        <div className={styles.linksWrap}>
          <p className={styles.switchText}>
            Already have an account?{" "}
            <Link href="/login" className={styles.linkHighlight}>
              Log in here →
            </Link>
          </p>
          <p className={styles.switchText}>
            Registered earlier?{" "}
            <Link href="/verify-email" className={styles.linkHighlight}>
              Verify email or resend code →
            </Link>
          </p>
          <div className={styles.divider}>
            <span>or</span>
          </div>
          <Link href="/intro" className={styles.introLink}>
            New here? Read what Margins is for & guide →
          </Link>
        </div>
      </div>
    </main>
  );
}
