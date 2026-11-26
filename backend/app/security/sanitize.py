"""Input sanitization and validation helpers."""

import html
import re
import unicodedata

CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
HTML_TAG_RE = re.compile(r"<[^>]*>")
ALLOWED_USERNAME_RE = re.compile(r"^[A-Za-z0-9 _\-\.]+$")
ROOM_ID_RE = re.compile(r"^RR-[A-Z0-9]{4,12}$")


def sanitize_username(raw_username: str, max_length: int = 24) -> str:
    """Validate and sanitize a player username against XSS and control characters."""
    if raw_username is None:
        raise ValueError("Username is required.")
    cleaned = unicodedata.normalize("NFKC", raw_username)
    cleaned = CONTROL_CHARS_RE.sub("", cleaned).strip()
    if "<" in cleaned or ">" in cleaned or HTML_TAG_RE.search(cleaned):
        raise ValueError("Username must not contain HTML or angle brackets.")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        raise ValueError("Username cannot be empty.")
    if len(cleaned) > max_length:
        raise ValueError(f"Username must be at most {max_length} characters.")
    if not ALLOWED_USERNAME_RE.match(cleaned):
        raise ValueError(
            "Username may only contain letters, numbers, spaces, underscores, hyphens, and periods."
        )
    # Escape defensively even though tags were rejected
    return html.escape(cleaned, quote=True)


def normalize_username(username: str) -> str:
    """Case-insensitive canonical form used to enforce uniqueness per room."""
    return username.strip().lower()


def validate_room_id(room_id: str) -> str:
    """Normalize and validate room ID format."""
    cleaned = (room_id or "").strip().upper()
    if not ROOM_ID_RE.match(cleaned):
        raise ValueError("Invalid room ID format.")
    return cleaned
