from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings

# Password hashing
password_hash = PasswordHash((BcryptHasher(),))


def hash_password(password: str) -> str:
    """Hash a plain password."""
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a hashed password.

    Any hashing-library error (for example a password over bcrypt's 72-byte
    limit) means the password cannot match, so it is treated as a failed check.
    """
    try:
        return password_hash.verify(plain_password, hashed_password)
    except PwdlibError:
        return False


def create_access_token(
    subject: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a JWT access token."""
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.access_token_expire_minutes)

    payload = {
        "sub": subject,
        "exp": expire,
        "iat": now,
    }

    return jwt.encode(
        payload,
        settings.secret_key,
        algorithm=settings.algorithm,
    )


def decode_access_token(token: str) -> Optional[str]:
    """
    Decode a JWT token and return the subject.
    Returns None if token is invalid or expired.
    """
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.algorithm],
            options={"require": ["exp", "sub"]},
        )
        return payload["sub"]
    except jwt.InvalidTokenError:
        return None