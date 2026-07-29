from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from enterprise_agent.config import Settings
from enterprise_agent.models import new_id

password_hash = PasswordHash.recommended()


def hash_password(value: str) -> str:
    return password_hash.hash(value)


def verify_password(value: str, hashed: str) -> bool:
    return password_hash.verify(value, hashed)


def hash_token(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str
    session_id: UUID
    family_id: UUID
    access_expires_in: int
    refresh_expires_at: datetime


def create_access_token(user_id: UUID, session_id: UUID, settings: Settings) -> tuple[str, int]:
    now = datetime.now(UTC)
    ttl = settings.access_token_ttl_minutes * 60
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "exp": now + timedelta(seconds=ttl),
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm="HS256"), ttl


def issue_token_pair(
    user_id: UUID,
    settings: Settings,
    *,
    session_id: UUID | None = None,
    family_id: UUID | None = None,
) -> TokenPair:
    sid = session_id or new_id()
    fid = family_id or new_id()
    access, ttl = create_access_token(user_id, sid, settings)
    return TokenPair(
        access_token=access,
        refresh_token=secrets.token_urlsafe(48),
        session_id=sid,
        family_id=fid,
        access_expires_in=ttl,
        refresh_expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
    )


def decode_access_token(token: str, settings: Settings) -> tuple[UUID, UUID]:
    payload = jwt.decode(
        token,
        settings.app_secret_key,
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
    )
    return UUID(payload["sub"]), UUID(payload["sid"])
