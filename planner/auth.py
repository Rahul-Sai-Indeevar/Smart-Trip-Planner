"""Server-side verification of Supabase access tokens for AI endpoints."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from config import get_ai_settings
from planner.errors import AuthenticationError, AuthUnavailableError


MAX_TOKEN_LENGTH = 8192
MAX_AUTH_RESPONSE_BYTES = 256 * 1024


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str | None = None


def _bearer_failure() -> AuthenticationError:
    return AuthenticationError("Your session has expired or is invalid. Sign in again.")


def verify_bearer_token(token: str) -> AuthenticatedUser:
    """Validate a Supabase user access token through the hosted Auth API.

    The token is sent only to the configured Supabase project over the server-side
    request; it is never logged, echoed in errors or trusted without verification.
    """

    cleaned = token.strip()
    if not cleaned or len(cleaned) > MAX_TOKEN_LENGTH or any(ch.isspace() for ch in cleaned):
        raise _bearer_failure()

    settings = get_ai_settings()
    if not settings.auth_configured:
        raise AuthUnavailableError(
            "AI features need server-side Supabase Auth verification. "
            "Configure SUPABASE_URL and SUPABASE_ANON_KEY on the API."
        )

    request = urllib.request.Request(
        f"{settings.supabase_url}/auth/v1/user",
        headers={
            "apikey": settings.supabase_anon_key or "",
            "Authorization": f"Bearer {cleaned}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=settings.auth_timeout_seconds) as response:
            payload = response.read(MAX_AUTH_RESPONSE_BYTES)
    except urllib.error.HTTPError as exc:
        if exc.code in {401, 403}:
            raise _bearer_failure() from None
        raise AuthUnavailableError(
            "Sign-in verification is unavailable right now. Please try again shortly."
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise AuthUnavailableError(
            "Sign-in verification is unavailable right now. Please try again shortly."
        ) from None

    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise AuthUnavailableError(
            "Sign-in verification is unavailable right now. Please try again shortly."
        ) from None

    if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not data["id"].strip():
        raise AuthUnavailableError(
            "Sign-in verification is unavailable right now. Please try again shortly."
        )
    email = data.get("email")
    return AuthenticatedUser(
        id=data["id"].strip(),
        email=email.strip() if isinstance(email, str) and email.strip() else None,
    )
