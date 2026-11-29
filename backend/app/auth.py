from dataclasses import dataclass
import time
from typing import Any, Optional
import jwt
from fastapi import Header, HTTPException
from .config import SUPABASE_JWT_SECRET
from .db import supabase_admin


@dataclass
class CurrentUser:
    user_id: str
    email: str | None


_TOKEN_CACHE: dict[str, tuple[float, CurrentUser]] = {}
_VERIFIED_CACHE: dict[str, float] = {}
_VERIFIED_TTL_SECONDS = 180.0


def invalidate_user_cache(uid: str) -> None:
    """Clear verification and token caches for a user (e.g., on account deletion)."""
    _VERIFIED_CACHE.pop(uid, None)
    stale_tokens = [tok for tok, (_, u) in _TOKEN_CACHE.items() if u.user_id == uid]
    for tok in stale_tokens:
        _TOKEN_CACHE.pop(tok, None)


def ensure_user_provisioned(auth_user: Any) -> None:
    """Ensure a confirmed auth user has a profile and active class membership."""
    uid = getattr(auth_user, "id", None)
    if not uid:
        return

    existing_profile = (
        supabase_admin.table("profiles")
        .select("id")
        .eq("id", uid)
        .maybe_single()
        .execute()
    )
    if existing_profile and existing_profile.data:
        return

    app_meta = getattr(auth_user, "app_metadata", None) or {}
    user_meta = getattr(auth_user, "user_metadata", None) or {}
    class_id = app_meta.get("class_id")

    # Google OAuth users who bypass the signup form have no class_id yet.
    # Auto-assign to the single active class so they can access the app.
    if not class_id:
        try:
            cls_res = supabase_admin.table("classes").select("id").limit(1).execute()
            if cls_res and cls_res.data:
                class_id = cls_res.data[0]["id"]
                supabase_admin.auth.admin.update_user_by_id(
                    uid, {"app_metadata": {**app_meta, "class_id": class_id}}
                )
        except Exception:
            pass

    if not class_id:
        return

    email = getattr(auth_user, "email", None) or ""
    raw_name = (
        user_meta.get("display_name")
        or user_meta.get("full_name")
        or user_meta.get("name")
        or email.split("@")[0]
        or "Student"
    ).strip()
    display_name = raw_name[:60]

    try:
        supabase_admin.table("profiles").insert(
            {"id": uid, "display_name": display_name, "role": "member"}
        ).execute()
    except Exception as exc:
        if "duplicate" not in str(exc).lower() and "23505" not in str(exc):
            raise

    try:
        supabase_admin.table("class_memberships").insert(
            {"user_id": uid, "class_id": class_id, "status": "active"}
        ).execute()
    except Exception as exc:
        if "duplicate" not in str(exc).lower() and "23505" not in str(exc):
            raise


def _verify_email_and_provision(uid: str, auth_user: Optional[Any] = None) -> None:
    """Verify user's email is confirmed in Supabase Auth before allowing access."""
    now = time.time()
    cached_exp = _VERIFIED_CACHE.get(uid)
    if cached_exp and now < cached_exp:
        return

    user_obj = auth_user
    if user_obj is None:
        try:
            res = supabase_admin.auth.admin.get_user_by_id(uid)
            user_obj = res.user if res else None
        except HTTPException:
            raise
        except Exception as exc:
            msg = str(exc).lower()
            if "not found" in msg or "404" in msg:
                raise HTTPException(401, "Account not found. Please log in again.")
            raise HTTPException(503, "Unable to verify account status right now.")

    if not user_obj:
        raise HTTPException(401, "Account not found. Please log in again.")

    if not getattr(user_obj, "email_confirmed_at", None):
        raise HTTPException(
            403,
            "Email verification required. Please verify your email address before accessing Margins."
        )

    ensure_user_provisioned(user_obj)
    _VERIFIED_CACHE[uid] = now + _VERIFIED_TTL_SECONDS


def get_current_user(authorization: str | None = Header(None)) -> CurrentUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing or invalid authorization header")
    token = authorization[7:].strip()

    now = time.time()
    if token in _TOKEN_CACHE:
        exp, user = _TOKEN_CACHE[token]
        if now < exp:
            _verify_email_and_provision(user.user_id)
            return user

    # Fast local cryptographic JWT decode (0.1ms)
    if SUPABASE_JWT_SECRET and SUPABASE_JWT_SECRET != "your-jwt-secret":
        try:
            payload = jwt.decode(
                token,
                SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                options={"verify_aud": False}
            )
            user = CurrentUser(user_id=payload["sub"], email=payload.get("email"))
            _verify_email_and_provision(user.user_id)
            _TOKEN_CACHE[token] = (now + 30.0, user)
            return user
        except HTTPException:
            raise
        except jwt.ExpiredSignatureError:
            raise HTTPException(401, "Session expired, please log in again")
        except jwt.InvalidTokenError:
            pass

    # Fallback to Supabase GoTrue server verification
    try:
        user_res = supabase_admin.auth.get_user(token)
        if user_res and user_res.user:
            user = CurrentUser(user_id=user_res.user.id, email=user_res.user.email)
            _verify_email_and_provision(user.user_id, auth_user=user_res.user)
            _TOKEN_CACHE[token] = (now + 30.0, user)
            return user
    except HTTPException:
        raise
    except Exception:
        pass

    raise HTTPException(401, "Invalid or expired token")
