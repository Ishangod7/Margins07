import re
import time
from typing import Optional, Any

UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def is_valid_uuid(value: Optional[str]) -> bool:
    """Return True if value is a well-formed UUID string."""
    return bool(value and UUID_RE.match(str(value).strip()))


def make_initials(name: str) -> str:
    """Build 1-2 character uppercase alphanumeric initials from a display name."""
    cleaned_parts = [re.sub(r"[^a-zA-Z0-9]", "", p) for p in (name or "").strip().split()]
    cleaned_parts = [p for p in cleaned_parts if p]
    if not cleaned_parts:
        return "?"
    if len(cleaned_parts) == 1:
        return cleaned_parts[0][:2].upper()
    return (cleaned_parts[0][0] + cleaned_parts[-1][0]).upper()


def fetch_profile_names(
    supabase_client: Any,
    user_ids: list[str],
    cache: Optional[dict[str, tuple[float, str]]] = None,
    ttl_seconds: float = 300.0,
) -> dict[str, str]:
    """Batch-fetch display_name for valid UUID user_ids with optional TTL caching."""
    now = time.time()
    name_map: dict[str, str] = {}
    missing_ids: list[str] = []

    for uid in {u for u in user_ids if u}:
        if cache is not None and uid in cache and now < cache[uid][0]:
            name_map[uid] = cache[uid][1]
        elif is_valid_uuid(uid):
            missing_ids.append(uid)

    if missing_ids:
        try:
            profiles = (
                supabase_client.table("profiles")
                .select("id, display_name")
                .in_("id", missing_ids)
                .execute()
                .data
                or []
            )
            for p in profiles:
                name_map[p["id"]] = p["display_name"]
                if cache is not None:
                    cache[p["id"]] = (now + ttl_seconds, p["display_name"])
        except Exception as exc:
            print("[PROFILE NAME ERROR]:", exc)

    return name_map
