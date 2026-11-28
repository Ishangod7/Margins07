import re
import time
from typing import Any, Optional
from urllib.parse import quote
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from ..config import ALLOWED_ORIGINS, FRONTEND_URL
from ..db import supabase_admin
from ..email_service import (
    has_custom_mailer,
    send_custom_verification_email,
    trigger_supabase_signup_resend,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Rate limiting buckets: {key: [timestamps]}
_SIGNUP_ATTEMPTS: dict[str, list[float]] = {}
_RESEND_IP_ATTEMPTS: dict[str, list[float]] = {}
_EMAIL_RESEND_LAST: dict[str, float] = {}

_MAX_SIGNUP_ATTEMPTS = 10
_MAX_RESEND_IP_ATTEMPTS = 5
_WINDOW_SECONDS = 300  # 5 minutes
_RESEND_COOLDOWN_SECONDS = 60

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_VERCEL_ORIGIN_RE = re.compile(r"^https://[a-z0-9-]+\.vercel\.app$")


class SignupRequest(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8)
    display_name: str = Field(min_length=1, max_length=60)
    invite_code: str
    consent_privacy: bool = Field(default=True, description="Affirmative consent to Privacy Notice under DPDP Act 2023")
    consent_terms: bool = Field(default=True, description="Affirmative agreement to Terms of Use")


class ResendVerificationRequest(BaseModel):
    email: str = Field(min_length=5, max_length=120)


def _check_rate_limit(
    bucket: dict[str, list[float]],
    key: str,
    max_attempts: int,
    window_seconds: int,
    error_message: str,
) -> None:
    now = time.time()
    history = bucket.setdefault(key, [])
    bucket[key] = [t for t in history if now - t < window_seconds]
    if len(bucket[key]) >= max_attempts:
        raise HTTPException(429, error_message)
    bucket[key].append(now)


def _validate_email(raw_email: str) -> str:
    email_clean = str(raw_email).strip().lower()
    if not _EMAIL_RE.match(email_clean):
        raise HTTPException(400, "Please enter a valid email address.")
    return email_clean


def _resolve_frontend_origin(request: Request) -> str:
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    allowed = {o.rstrip("/") for o in ALLOWED_ORIGINS} | {
        FRONTEND_URL,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    }
    if origin and (origin in allowed or _VERCEL_ORIGIN_RE.match(origin)):
        return origin
    return FRONTEND_URL


def _find_auth_user_by_email(email_clean: str) -> Optional[Any]:
    """Locate a user in Supabase Auth by email across paginated admin results."""
    page = 1
    per_page = 200
    while page <= 10:
        users = supabase_admin.auth.admin.list_users(page=page, per_page=per_page) or []
        for u in users:
            if (getattr(u, "email", None) or "").strip().lower() == email_clean:
                return u
        if len(users) < per_page:
            break
        page += 1
    return None


def _send_verification_for_existing_user(
    auth_user: Any,
    email_clean: str,
    frontend_origin: str,
    class_id: Optional[str] = None,
) -> None:
    callback_url = f"{frontend_origin}/auth/callback"
    app_meta = dict(getattr(auth_user, "app_metadata", None) or {})
    if class_id and not app_meta.get("class_id"):
        app_meta["class_id"] = class_id
        supabase_admin.auth.admin.update_user_by_id(auth_user.id, {"app_metadata": app_meta})

    if has_custom_mailer():
        user_meta = getattr(auth_user, "user_metadata", None) or {}
        display_name = user_meta.get("display_name") or email_clean.split("@")[0]
        link_res = supabase_admin.auth.admin.generate_link(
            {
                "type": "magiclink",
                "email": email_clean,
                "options": {"redirect_to": callback_url},
            }
        )
        token_hash = link_res.properties.hashed_token
        otp_code = link_res.properties.email_otp
        verify_url = f"{callback_url}?token_hash={quote(token_hash)}&type=magiclink"
        send_custom_verification_email(email_clean, display_name, verify_url, otp_code)
    else:
        trigger_supabase_signup_resend(email_clean, callback_url)

    _EMAIL_RESEND_LAST[email_clean] = time.time()


@router.post("/signup")
def signup(body: SignupRequest, request: Request):
    # 1. Rate limiting check
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(
        _SIGNUP_ATTEMPTS,
        client_ip,
        _MAX_SIGNUP_ATTEMPTS,
        _WINDOW_SECONDS,
        "Too many registration attempts from this connection. Please wait 5 minutes before trying again.",
    )

    # 2. Consent checks (DPDP Act affirmative consent)
    if not body.consent_privacy:
        raise HTTPException(
            400,
            "Affirmative consent to the Privacy Notice is required to register an account."
        )
    if not body.consent_terms:
        raise HTTPException(
            400,
            "Agreement to the Margins Community Terms of Use is required to register."
        )

    # 3. Email format validation (open to any email domain for now)
    email_clean = _validate_email(body.email)

    # 4. Invite code verification
    cls = (
        supabase_admin.table("classes")
        .select("id")
        .eq("invite_code", body.invite_code.strip().upper())
        .maybe_single()
        .execute()
    )
    if not cls or not cls.data:
        raise HTTPException(
            400,
            "Invalid or expired invite code. Please contact your Class Representative (CR) for the active Division A code."
        )
    class_id = cls.data["id"]

    display_name = body.display_name.strip()
    frontend_origin = _resolve_frontend_origin(request)
    callback_url = f"{frontend_origin}/auth/callback"

    # 5. Create unconfirmed user and dispatch verification email
    uid: Optional[str] = None
    try:
        if has_custom_mailer():
            link_res = supabase_admin.auth.admin.generate_link(
                {
                    "type": "signup",
                    "email": email_clean,
                    "password": body.password,
                    "options": {
                        "data": {"display_name": display_name},
                        "redirect_to": callback_url,
                    },
                }
            )
            uid = link_res.user.id
            supabase_admin.auth.admin.update_user_by_id(
                uid, {"app_metadata": {"class_id": class_id}}
            )
            verify_url = (
                f"{callback_url}?token_hash={quote(link_res.properties.hashed_token)}&type=signup"
            )
            send_custom_verification_email(
                email_clean, display_name, verify_url, link_res.properties.email_otp
            )
            _EMAIL_RESEND_LAST[email_clean] = time.time()
        else:
            created = supabase_admin.auth.admin.create_user(
                {
                    "email": email_clean,
                    "password": body.password,
                    "email_confirm": False,
                    "user_metadata": {"display_name": display_name},
                    "app_metadata": {"class_id": class_id},
                }
            )
            uid = created.user.id
            trigger_supabase_signup_resend(email_clean, callback_url)
            _EMAIL_RESEND_LAST[email_clean] = time.time()

    except HTTPException:
        if uid:
            try:
                supabase_admin.auth.admin.delete_user(uid)
            except Exception:
                pass
        raise
    except Exception as exc:
        if uid:
            try:
                supabase_admin.auth.admin.delete_user(uid)
            except Exception:
                pass
        msg = str(exc)
        if any(k in msg.lower() for k in ("already", "exists", "registered")):
            existing = _find_auth_user_by_email(email_clean)
            if existing and not getattr(existing, "email_confirmed_at", None):
                last_sent = _EMAIL_RESEND_LAST.get(email_clean, 0.0)
                if time.time() - last_sent >= _RESEND_COOLDOWN_SECONDS:
                    try:
                        _send_verification_for_existing_user(
                            existing, email_clean, frontend_origin, class_id=class_id
                        )
                    except HTTPException:
                        pass
                return {
                    "ok": True,
                    "requires_verification": True,
                    "already_registered_unverified": True,
                    "email": email_clean,
                    "message": "This email is registered and awaiting verification. Check your inbox for a verification link or code.",
                }
            raise HTTPException(
                409,
                "An account with this email already exists. Please log in."
            )
        raise HTTPException(400, msg)

    return {
        "ok": True,
        "requires_verification": True,
        "email": email_clean,
        "message": "Account created! Check your inbox for your verification link or 6-digit code.",
    }


@router.post("/resend-verification")
def resend_verification(body: ResendVerificationRequest, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(
        _RESEND_IP_ATTEMPTS,
        client_ip,
        _MAX_RESEND_IP_ATTEMPTS,
        _WINDOW_SECONDS,
        "Too many verification email requests. Please wait 5 minutes before trying again.",
    )

    email_clean = _validate_email(body.email)

    now = time.time()
    last_sent = _EMAIL_RESEND_LAST.get(email_clean, 0.0)
    elapsed = now - last_sent
    if elapsed < _RESEND_COOLDOWN_SECONDS:
        wait_secs = int(_RESEND_COOLDOWN_SECONDS - elapsed) + 1
        raise HTTPException(
            429,
            f"Please wait {wait_secs} seconds before requesting another verification email."
        )

    existing = _find_auth_user_by_email(email_clean)
    if not existing:
        # Generic response prevents email enumeration while recording cooldown
        _EMAIL_RESEND_LAST[email_clean] = now
        return {
            "ok": True,
            "message": "If an unverified account exists for this email, a fresh verification email has been sent.",
        }

    if getattr(existing, "email_confirmed_at", None):
        return {
            "ok": True,
            "already_verified": True,
            "message": "Your email is already verified. You can log in now.",
        }

    frontend_origin = _resolve_frontend_origin(request)
    _send_verification_for_existing_user(existing, email_clean, frontend_origin)

    return {
        "ok": True,
        "message": "Verification email sent! Check your inbox (and Spam/Junk folder).",
    }
