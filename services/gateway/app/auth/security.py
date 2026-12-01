import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a plaintext password using the recommended Argon2 configuration."""
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its stored hash."""
    return password_hasher.verify(password, password_hash)


def hash_session_token(token: str) -> str:
    """Return the SHA-256 digest of a session token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(
    user_id: UUID,
    session_id: UUID,
    secret_key: str,
    expires_at: datetime,
) -> str:
    """Create a signed JWT associated with a database session."""
    if expires_at.tzinfo is None:
        raise ValueError("Token expiration must be timezone-aware")

    now = datetime.now(UTC)

    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "jti": str(uuid4()),
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(payload, secret_key, algorithm="HS256")


def decode_access_token(token: str, secret_key: str) -> dict:
    """Validate a signed JWT and return its claims."""
    return jwt.decode(
        token,
        secret_key,
        algorithms=["HS256"],
        options={
            "require": ["sub", "sid", "jti", "iat", "exp"],
        },
    )
