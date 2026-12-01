from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_session_token,
    verify_password,
)


def test_password_hashing():
    password = "correct-horse-battery-staple"

    password_hash = hash_password(password)

    assert password_hash != password
    assert verify_password(password, password_hash)
    assert not verify_password("wrong-password", password_hash)


def test_session_token_hashing():
    token = "example-session-token"

    digest = hash_session_token(token)

    assert len(digest) == 64
    assert digest == hash_session_token(token)
    assert digest != token


def test_access_token_round_trip():
    user_id = uuid4()
    session_id = uuid4()
    secret = "x" * 32
    expires_at = datetime.now(UTC) + timedelta(minutes=15)

    token = create_access_token(
        user_id,
        session_id,
        secret,
        expires_at,
    )
    claims = decode_access_token(token, secret)

    assert claims["sub"] == str(user_id)
    assert claims["sid"] == str(session_id)
    assert claims["jti"]
    assert claims["exp"]


def test_access_token_rejects_wrong_secret():
    token = create_access_token(
        uuid4(),
        uuid4(),
        "x" * 32,
        datetime.now(UTC) + timedelta(minutes=15),
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, "y" * 32)


def test_access_token_requires_timezone_aware_expiration():
    with pytest.raises(ValueError, match="timezone-aware"):
        create_access_token(
            uuid4(),
            uuid4(),
            "x" * 32,
            datetime.now(),
        )
