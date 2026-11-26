"""Cryptographic token generation, verification, and hashing utilities."""

import hashlib
import hmac
import secrets
from typing import Tuple

from app.core.config import get_settings

ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # Excludes ambiguous 0/O, 1/I


def generate_room_id(length: int = 6) -> str:
    """Generate an unpredictable room code like RR-X7K29P."""
    code = "".join(secrets.choice(ROOM_ALPHABET) for _ in range(length))
    return f"RR-{code}"


def generate_host_token() -> Tuple[str, str]:
    """Return (raw_host_token, token_hash) using SHA-256 + server secret pepper."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_host_token(raw)


def hash_host_token(raw_token: str) -> str:
    """Compute keyed HMAC-SHA256 hash of a host token for safe DB storage."""
    settings = get_settings()
    return hmac.new(
        settings.host_token_secret.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_host_token(raw_token: str, stored_hash: str) -> bool:
    """Constant-time verification of a host token against its stored hash."""
    if not raw_token or not stored_hash:
        return False
    expected = hash_host_token(raw_token)
    return hmac.compare_digest(expected, stored_hash)


def generate_player_session_token() -> str:
    """Generate a cryptographically secure, unpredictable player session ID."""
    return secrets.token_urlsafe(32)


def sign_player_session(session_id: str, match_id: str) -> str:
    """Create a signed session credential `session_id.sig`."""
    settings = get_settings()
    sig = hmac.new(
        settings.player_session_secret.encode("utf-8"),
        f"{session_id}:{match_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:32]
    return f"{session_id}.{sig}"


def verify_player_session_signature(signed_token: str, match_id: str) -> str | None:
    """Verify signed player token and return raw session_id if valid."""
    if not signed_token or "." not in signed_token:
        return None
    session_id, sig = signed_token.rsplit(".", 1)
    settings = get_settings()
    expected = hmac.new(
        settings.player_session_secret.encode("utf-8"),
        f"{session_id}:{match_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:32]
    if hmac.compare_digest(sig, expected):
        return session_id
    return None
