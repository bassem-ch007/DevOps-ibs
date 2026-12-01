from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import Session, User
from app.auth.security import (
    create_access_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.config import Settings


async def create_user_session(
    db: AsyncSession,
    user: User,
    settings: Settings,
) -> tuple[Session, str]:
    """Create a persisted session and return it with its signed JWT."""
    now = datetime.now(UTC)
    expires_at = now + timedelta(days=settings.session_lifetime_days)
    session_id = uuid4()

    token = create_access_token(
        user_id=user.id,
        session_id=session_id,
        secret_key=settings.jwt_secret_key.get_secret_value(),
        expires_at=expires_at,
    )

    session = Session(
        id=session_id,
        user_id=user.id,
        token_hash=hash_session_token(token),
        expires_at=expires_at,
    )

    db.add(session)
    await db.commit()
    await db.refresh(session)

    return session, token



async def register_user(
    db: AsyncSession,
    email: str,
    password: str,
    full_name: str | None = None,
) -> User:
    """Create a user account; database uniqueness protects concurrent registrations."""
    normalized_email = email.strip().lower()
    normalized_name = full_name.strip() if full_name else None
    user = User(
        email=normalized_email,
        full_name=normalized_name or None,
        password_hash=hash_password(password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate_user(
    db: AsyncSession,
    email: str,
    password: str,
) -> User | None:
    """Return an active user when the supplied credentials are valid."""
    normalized_email = email.strip().lower()

    result = await db.execute(
        select(User).where(User.email == normalized_email)
    )
    user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        return None

    if not verify_password(password, user.password_hash):
        return None

    return user


async def get_authenticated_user(
    db: AsyncSession,
    token: str,
    settings: Settings,
) -> User | None:
    """Return the user only when the JWT and its database session are valid."""
    import jwt

    from app.auth.security import decode_access_token

    try:
        claims = decode_access_token(
            token,
            settings.jwt_secret_key.get_secret_value(),
        )
        user_id = UUID(claims["sub"])
        session_id = UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError):
        return None

    result = await db.execute(
        select(User)
        .join(Session, Session.user_id == User.id)
        .where(
            User.id == user_id,
            User.is_active.is_(True),
            Session.id == session_id,
            Session.token_hash == hash_session_token(token),
            Session.revoked_at.is_(None),
            Session.expires_at > datetime.now(UTC),
        )
    )

    return result.scalar_one_or_none()


async def revoke_user_session(
    db: AsyncSession,
    token: str,
    settings: Settings,
) -> bool:
    """Revoke the database session associated with a valid access token."""
    import jwt

    from app.auth.security import decode_access_token

    try:
        claims = decode_access_token(
            token,
            settings.jwt_secret_key.get_secret_value(),
        )
        user_id = UUID(claims["sub"])
        session_id = UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError):
        return False

    result = await db.execute(
        select(Session).where(
            Session.id == session_id,
            Session.user_id == user_id,
            Session.token_hash == hash_session_token(token),
            Session.revoked_at.is_(None),
            Session.expires_at > datetime.now(UTC),
        )
    )
    session = result.scalar_one_or_none()

    if session is None:
        return False

    session.revoked_at = datetime.now(UTC)
    await db.commit()
    return True
