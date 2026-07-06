"""Auth wiring: the `Principal`, a demo-login endpoint, and the principal dependency.

CONCEPT: OIDC / JWT auth (see docs/concepts/auth-ratelimit.md)

`get_principal` reads a JWT from the `access_token` cookie (or `Authorization: Bearer`),
verifies it, and returns a `Principal`. If there's no/invalid token it **auto-provisions the
demo sandbox user** (master spec: "demo mode = auto-provisioned sandbox user") so the demo is
frictionless — while still exercising real JWT verification when a token is present.

`require_scope` is a dependency factory for endpoints that need a specific role — the API-
level analogue of the tool scopes in the chat runtime (defense in depth, ADR-004).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from portfoliopilot.adapters.auth import create_access_token, decode_access_token
from portfoliopilot.config import DEMO_OWNER, get_settings

# API-level roles (distinct from the chat tool scopes). Viewer can read; admin is reserved.
SCOPE_VIEWER = "viewer"
SCOPE_ADMIN = "admin"

router = APIRouter(prefix="/auth", tags=["auth"])


@dataclass(frozen=True)
class Principal:
    subject: str
    scopes: list[str] = field(default_factory=list)

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes


_DEMO_PRINCIPAL = Principal(subject=DEMO_OWNER, scopes=[SCOPE_VIEWER])


def _read_token(request: Request) -> str | None:
    """Extract the JWT from the cookie or the Authorization header."""
    cookie = request.cookies.get("access_token")
    if cookie:
        return cookie
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth.removeprefix("Bearer ").strip()
    return None


def get_principal(request: Request) -> Principal:
    """Resolve the caller. Valid token -> its claims; otherwise the demo sandbox user."""
    token = _read_token(request)
    if not token:
        return _DEMO_PRINCIPAL
    try:
        claims = decode_access_token(token, secret=get_settings().jwt_secret)
    except jwt.PyJWTError:
        # An *invalid* token is a client error — don't silently fall back to demo here,
        # or a tampered token would be indistinguishable from anonymous. Reject it.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from None
    scopes = claims.get("scopes", [])
    return Principal(
        subject=str(claims["sub"]), scopes=list(scopes) if isinstance(scopes, list) else []
    )


def require_scope(scope: str) -> Callable[..., Principal]:
    """Dependency factory: 403 unless the principal holds `scope`."""

    def _dep(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.has_scope(scope):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires scope: {scope}")
        return principal

    return _dep


@router.post("/demo-login")
async def demo_login(response: Response) -> dict[str, str]:
    """Issue a short-lived demo JWT and set it as an httponly cookie.

    Frictionless: no credentials needed (it's a sandbox). Demonstrates the token flow the
    SSE UI can use (EventSource can't set Authorization headers, so we use a cookie).
    """
    settings = get_settings()
    token = create_access_token(
        DEMO_OWNER,
        [SCOPE_VIEWER],
        secret=settings.jwt_secret,
        expires_minutes=settings.jwt_expiry_minutes,
    )
    response.set_cookie(
        "access_token",
        token,
        httponly=True,
        samesite="lax",
        max_age=settings.jwt_expiry_minutes * 60,
    )
    return {"access_token": token, "token_type": "bearer"}
