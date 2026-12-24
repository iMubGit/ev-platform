from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import settings
from app.core.security import create_access_token, decode_access_token


def forge(payload, key=None, algorithm="HS256"):
    """Build a token the way an attacker or a buggy client might."""
    return jwt.encode(
        payload,
        settings.secret_key if key is None else key,
        algorithm=algorithm,
    )


def valid_payload(**overrides):
    payload = {
        "sub": "user-1",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    payload.update(overrides)
    return payload


def test_a_token_we_create_decodes_to_its_subject():
    token = create_access_token(subject="user-1")

    assert decode_access_token(token) == "user-1"


def test_expired_token_is_rejected():
    token = forge(valid_payload(exp=datetime.now(timezone.utc) - timedelta(seconds=5)))

    assert decode_access_token(token) is None


def test_token_signed_with_another_key_is_rejected():
    token = forge(valid_payload(), key="another-secret-key-that-is-long-enough-1234")

    assert decode_access_token(token) is None


def test_unsigned_token_is_rejected():
    token = jwt.encode(valid_payload(), key=None, algorithm="none")

    assert decode_access_token(token) is None


def test_token_using_a_different_algorithm_is_rejected():
    # Right key, wrong algorithm: the accepted algorithm must be pinned.
    token = forge(valid_payload(), algorithm="HS512")

    assert decode_access_token(token) is None


def test_token_without_expiry_is_rejected():
    token = forge({"sub": "user-1"})

    assert decode_access_token(token) is None


def test_token_without_subject_is_rejected():
    token = forge({"exp": datetime.now(timezone.utc) + timedelta(minutes=5)})

    assert decode_access_token(token) is None


def test_tampered_token_is_rejected():
    token = create_access_token(subject="user-1")
    header, payload, signature = token.split(".")
    flipped = signature[:-1] + ("A" if signature[-1] != "A" else "B")

    assert decode_access_token(f"{header}.{payload}.{flipped}") is None


@pytest.mark.parametrize("garbage", ["", "not-a-token", "a.b.c", "..."])
def test_garbage_is_rejected(garbage):
    assert decode_access_token(garbage) is None
