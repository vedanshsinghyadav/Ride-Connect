import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet

from app.core.config import get_settings

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False


def sha256_hex(value: str) -> str:
    """Only for long random values such as tokens. Anything short enough to guess needs keyed_hash."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def keyed_hash(value: str) -> str:
    """For looking up short values. Without the server's key, trying every possible one reveals nothing.

    The key goes over the plain hash because migration 0004 had only plain hashes to convert.
    """
    key = get_settings().LOOKUP_HASH_KEY.encode("utf-8")
    return hmac.new(key, sha256_hex(value).encode("utf-8"), hashlib.sha256).hexdigest()


def encrypt_bytes(plaintext: bytes) -> bytes:
    return Fernet(get_settings().DATA_ENCRYPTION_KEY.encode("utf-8")).encrypt(plaintext)


def decrypt_bytes(ciphertext: bytes) -> bytes:
    return Fernet(get_settings().DATA_ENCRYPTION_KEY.encode("utf-8")).decrypt(ciphertext)


def encrypt_sensitive(plaintext: str) -> bytes:
    return encrypt_bytes(plaintext.encode("utf-8"))


def decrypt_sensitive(ciphertext: bytes) -> str:
    return decrypt_bytes(ciphertext).decode("utf-8")


def generate_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def create_access_token(subject: str, roles: list[str], is_verified_student: bool) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": "access",
        "roles": roles,
        "verified": is_verified_student,
        "iat": now,
        "exp": now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(subject: str, jti: str | None = None) -> tuple[str, str, datetime]:
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    token_id = jti or secrets.token_urlsafe(24)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": "refresh",
        "jti": token_id,
        "iat": now,
        "exp": expires_at,
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, token_id, expires_at


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
