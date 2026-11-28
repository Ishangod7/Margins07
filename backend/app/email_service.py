import html
import smtplib
import ssl
from email.message import EmailMessage
from typing import Optional
import httpx
from fastapi import HTTPException
from .config import (
    RESEND_API_KEY,
    RESEND_FROM_EMAIL,
    SMTP_FROM_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USER,
    SUPABASE_SERVICE_ROLE_KEY,
    SUPABASE_URL,
)


def has_custom_mailer() -> bool:
    """Return True if a custom email transport (Resend or SMTP) is configured."""
    if RESEND_API_KEY:
        return True
    if SMTP_HOST and SMTP_USER and SMTP_PASSWORD:
        return True
    return False


def _build_verification_email(display_name: str, verify_url: str, otp_code: Optional[str]) -> tuple[str, str, str]:
    """Build subject, plain-text, and sketchbook-themed HTML verification email."""
    safe_name = html.escape(display_name or "Student")
    safe_url = html.escape(verify_url, quote=True)
    safe_otp = html.escape(otp_code) if otp_code else None

    subject = "Verify your email for Margins"

    otp_text = f"\nVerification code: {otp_code}\n" if otp_code else ""
    text_body = (
        f"Hi {display_name or 'Student'},\n\n"
        "Welcome to Margins (TCET Mumbai AI&DS Division A).\n"
        "Please verify your email address to unlock your study desk.\n\n"
        f"Verify using this link:\n{verify_url}\n"
        f"{otp_text}\n"
        "If you did not try to create a Margins account, you can safely ignore this email.\n"
        "— Margins · Division A"
    )

    otp_html = ""
    if safe_otp:
        otp_html = f"""
        <div style="margin:20px 0;padding:14px 16px;background:#fbf8ec;border:1.5px dashed #282722;text-align:center;">
          <div style="font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:#59564f;margin-bottom:6px;font-weight:700;">
            Or enter this verification code
          </div>
          <div style="font-family:'Courier New',monospace;font-size:28px;font-weight:700;letter-spacing:6px;color:#282722;">
            {safe_otp}
          </div>
        </div>
        """

    html_body = f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:24px;background-color:#e9dfcb;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#282722;">
  <div style="max-width:480px;margin:0 auto;background:#fffdf5;border:2px solid #282722;box-shadow:5px 6px 0 #282722;padding:28px 24px;">
    <div style="font-size:12px;font-weight:700;letter-spacing:0.12em;text-transform:uppercase;color:#3b64a3;margin-bottom:10px;">
      MARGINS · TCET AI&amp;DS DIV A
    </div>
    <h1 style="margin:0 0 10px;font-size:24px;line-height:1.2;color:#282722;">
      Verify your email address
    </h1>
    <p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#49463e;">
      Hi {safe_name}, confirm that you own this email address to finish joining Division A&apos;s private study desk.
    </p>
    <div style="margin:22px 0;">
      <a href="{safe_url}"
         style="display:inline-block;padding:12px 20px;background:#edd779;border:2px solid #282722;color:#282722;font-weight:700;font-size:14px;text-decoration:none;">
        Verify Email Address &rarr;
      </a>
    </div>
    {otp_html}
    <p style="margin:18px 0 0;font-size:12px;line-height:1.5;color:#69665d;">
      If the button does not work, copy and paste this link into your browser:<br />
      <span style="word-break:break-all;color:#3b64a3;">{safe_url}</span>
    </p>
    <hr style="border:none;border-top:1.5px dashed rgba(40,39,34,0.2);margin:20px 0;" />
    <p style="margin:0;font-size:11.5px;color:#69665d;">
      If you did not sign up for Margins, you can ignore this email safely.
    </p>
  </div>
</body>
</html>"""

    return subject, text_body, html_body


def send_custom_verification_email(
    to_email: str,
    display_name: str,
    verify_url: str,
    otp_code: Optional[str] = None,
) -> None:
    """Send verification email via Resend API or SMTP."""
    subject, text_body, html_body = _build_verification_email(display_name, verify_url, otp_code)

    if RESEND_API_KEY:
        try:
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": RESEND_FROM_EMAIL,
                    "to": [to_email],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                },
                timeout=15.0,
            )
            if resp.status_code >= 400:
                raise HTTPException(502, f"Email provider error ({resp.status_code}). Please try again shortly.")
            return
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(502, f"Could not deliver verification email: {exc}")

    if SMTP_HOST and SMTP_USER and SMTP_PASSWORD:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = SMTP_FROM_EMAIL
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        try:
            ctx = ssl.create_default_context()
            if SMTP_PORT == 465:
                with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx, timeout=15) as server:
                    server.login(SMTP_USER, SMTP_PASSWORD)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
                    server.starttls(context=ctx)
                    server.login(SMTP_USER, SMTP_PASSWORD)
                    server.send_message(msg)
            return
        except Exception as exc:
            raise HTTPException(502, f"Could not deliver verification email via SMTP: {exc}")

    raise HTTPException(500, "Custom mailer is not configured.")


def trigger_supabase_signup_resend(email: str, redirect_to: str) -> None:
    """Trigger Supabase GoTrue's built-in signup confirmation email statelessly."""
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(500, "Supabase authentication server is not configured.")

    try:
        resp = httpx.post(
            f"{SUPABASE_URL.rstrip('/')}/auth/v1/resend",
            params={"redirect_to": redirect_to},
            headers={
                "apikey": SUPABASE_SERVICE_ROLE_KEY,
                "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
                "Content-Type": "application/json;charset=UTF-8",
            },
            json={"type": "signup", "email": email},
            timeout=15.0,
        )
    except Exception as exc:
        raise HTTPException(502, f"Could not reach verification mail server: {exc}")

    if resp.status_code == 429:
        raise HTTPException(
            429,
            "Verification email limit reached on the mail server. Please wait 60 seconds and try again."
        )

    if resp.status_code >= 400:
        data = {}
        try:
            data = resp.json()
        except Exception:
            pass
        detail = data.get("msg") or data.get("message") or data.get("error_description") or resp.text
        raise HTTPException(400, f"Could not send verification email: {detail}")
