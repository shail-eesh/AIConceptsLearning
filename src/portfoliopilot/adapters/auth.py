"""JWT issue/verify — the OIDC-shaped demo auth mechanism.

CONCEPT: OIDC / JWT auth (see docs/concepts/auth-ratelimit.md)

A JWT is a signed, self-contained token carrying claims (who you are, what you can do,
when it expires). We issue short-lived HS256 tokens for a demo user; a real deployment
swaps this for tokens minted by an OIDC provider (Auth0/Cognito) verified with their public
keys — the *verification shape* here is the same.

Only the signing/verifying primitives live here; the HTTP wiring is in `api/security.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt

_ALGORITHM = "HS256"


def create_access_token(
    subject: str,
    scopes: list[str],
    *,
    secret: str,
    expires_minutes: int,
) -> str:
    """Mint a signed JWT for `subject` with `scopes`, expiring in `expires_minutes`."""
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "scopes": scopes,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def decode_access_token(token: str, *, secret: str) -> dict[str, object]:
    """Verify signature + expiry and return the claims. Raises jwt.PyJWTError on failure."""
    return jwt.decode(token, secret, algorithms=[_ALGORITHM])
