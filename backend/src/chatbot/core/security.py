from __future__ import annotations

import base64
import hashlib
import hmac
import secrets


def create_session_token() -> str:
    """Create an opaque browser session token with 256 bits of entropy."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_pkce_pair() -> tuple[str, str]:
    """Return an RFC 7636 verifier and S256 challenge."""
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    return verifier, challenge


def verify_oauth_state(expected: str, received: str) -> bool:
    return hmac.compare_digest(expected, received)


def create_csrf_token(session_token: str, secret: str) -> str:
    digest = hmac.new(secret.encode(), session_token.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def verify_csrf_token(session_token: str, secret: str, received: str) -> bool:
    return verify_oauth_state(create_csrf_token(session_token, secret), received)
