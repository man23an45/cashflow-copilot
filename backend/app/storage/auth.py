"""Verify the Supabase session token sent as `Authorization: Bearer <jwt>`.

Projects with JWT signing keys are verified against the project's public keys
(JWKS); projects on the legacy shared secret set SUPABASE_JWT_SECRET instead.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

import jwt


@dataclass(frozen=True)
class User:
    id: str
    email: str


class AuthError(Exception):
    pass


def _supabase_url() -> str:
    return (os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")


@lru_cache(maxsize=1)
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{_supabase_url()}/auth/v1/.well-known/jwks.json", cache_keys=True)


def verify(token: str) -> User:
    try:
        secret = os.environ.get("SUPABASE_JWT_SECRET")
        if secret:
            claims = jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated")
        else:
            if not _supabase_url():
                raise AuthError("Sign-in isn't configured on this server.")
            key = _jwks().get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=["RS256", "ES256"], audience="authenticated")
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Your session has expired. Please sign in again.") from exc
    except jwt.PyJWTError as exc:
        raise AuthError("Couldn't verify your sign-in. Please sign in again.") from exc
    if not claims.get("sub"):
        raise AuthError("Couldn't verify your sign-in. Please sign in again.")
    return User(id=claims["sub"], email=claims.get("email", ""))
