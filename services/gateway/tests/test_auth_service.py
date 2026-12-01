from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from app.auth.security import decode_access_token, hash_session_token
from app.auth.service import create_user_session
from app.config import Settings


async def test_create_user_session():
    user_id = uuid4()
    user = SimpleNamespace(id=user_id)
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost:5432/test",
        rabbitmq_url="amqp://test:test@localhost:5672/test",
        jwt_secret_key="x" * 32,
        smtp_host="localhost",
        smtp_username="test",
        smtp_password="test",
        smtp_from_address="test@example.com",
        session_lifetime_days=7,
    )

    db = MagicMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    session, token = await create_user_session(db, user, settings)

    claims = decode_access_token(
        token,
        settings.jwt_secret_key.get_secret_value(),
    )

    assert session.user_id == user_id
    assert session.token_hash == hash_session_token(token)
    assert session.token_hash != token
    assert claims["sub"] == str(user_id)
    assert claims["sid"] == str(session.id)

    expires_at = datetime.fromtimestamp(claims["exp"], UTC)
    assert abs(
        (expires_at - session.expires_at).total_seconds()
    ) <= 1

    assert timedelta(days=6) < session.expires_at - datetime.now(UTC)
    db.add.assert_called_once_with(session)
    db.commit.assert_awaited_once()
    db.refresh.assert_awaited_once_with(session)


async def test_authenticate_user_success():
    from app.auth.security import hash_password
    from app.auth.service import authenticate_user

    user = SimpleNamespace(
        email="user@example.com",
        password_hash=hash_password("correct-password"),
        is_active=True,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user

    db = MagicMock()
    db.execute = AsyncMock(return_value=result)

    authenticated = await authenticate_user(
        db, "  USER@EXAMPLE.COM ", "correct-password"
    )

    assert authenticated is user
    db.execute.assert_awaited_once()


async def test_authenticate_user_rejects_wrong_password():
    from app.auth.security import hash_password
    from app.auth.service import authenticate_user

    user = SimpleNamespace(
        email="user@example.com",
        password_hash=hash_password("correct-password"),
        is_active=True,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user

    db = MagicMock()
    db.execute = AsyncMock(return_value=result)

    assert await authenticate_user(
        db, "user@example.com", "wrong-password"
    ) is None


async def test_authenticate_user_rejects_unknown_user():
    from app.auth.service import authenticate_user

    result = MagicMock()
    result.scalar_one_or_none.return_value = None

    db = MagicMock()
    db.execute = AsyncMock(return_value=result)

    assert await authenticate_user(
        db, "unknown@example.com", "any-password"
    ) is None


async def test_authenticate_user_rejects_inactive_user():
    from app.auth.security import hash_password
    from app.auth.service import authenticate_user

    user = SimpleNamespace(
        email="user@example.com",
        password_hash=hash_password("correct-password"),
        is_active=False,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user

    db = MagicMock()
    db.execute = AsyncMock(return_value=result)

    assert await authenticate_user(
        db, "user@example.com", "correct-password"
    ) is None


async def test_get_authenticated_user_success():
    from app.auth.service import get_authenticated_user

    user_id = uuid4()
    user = SimpleNamespace(id=user_id, is_active=True)
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost:5432/test",
        rabbitmq_url="amqp://test:test@localhost:5672/test",
        jwt_secret_key="x" * 32,
        smtp_host="localhost",
        smtp_username="test",
        smtp_password="test",
        smtp_from_address="test@example.com",
    )
    expires_at = datetime.now(UTC) + timedelta(days=7)

    from app.auth.security import create_access_token

    token = create_access_token(
        user_id,
        uuid4(),
        settings.jwt_secret_key.get_secret_value(),
        expires_at,
    )

    result = MagicMock()
    result.scalar_one_or_none.return_value = user

    db = MagicMock()
    db.execute = AsyncMock(return_value=result)

    authenticated = await get_authenticated_user(db, token, settings)

    assert authenticated is user
    db.execute.assert_awaited_once()


async def test_get_authenticated_user_rejects_invalid_token():
    from app.auth.service import get_authenticated_user

    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost:5432/test",
        rabbitmq_url="amqp://test:test@localhost:5672/test",
        jwt_secret_key="x" * 32,
        smtp_host="localhost",
        smtp_username="test",
        smtp_password="test",
        smtp_from_address="test@example.com",
    )

    db = MagicMock()
    db.execute = AsyncMock()

    authenticated = await get_authenticated_user(
        db,
        "not-a-valid-jwt",
        settings,
    )

    assert authenticated is None
    db.execute.assert_not_awaited()


async def test_revoke_user_session_success():
    from app.auth.security import create_access_token, hash_session_token
    from app.auth.service import revoke_user_session

    user_id = uuid4()
    session_id = uuid4()
    expires_at = datetime.now(UTC) + timedelta(days=7)
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost:5432/test",
        rabbitmq_url="amqp://test:test@localhost:5672/test",
        jwt_secret_key="x" * 32,
        smtp_host="localhost",
        smtp_username="test",
        smtp_password="test",
        smtp_from_address="test@example.com",
    )
    token = create_access_token(
        user_id,
        session_id,
        settings.jwt_secret_key.get_secret_value(),
        expires_at,
    )
    session = SimpleNamespace(
        id=session_id,
        user_id=user_id,
        token_hash=hash_session_token(token),
        expires_at=expires_at,
        revoked_at=None,
    )

    result = MagicMock()
    result.scalar_one_or_none.return_value = session

    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    db.commit = AsyncMock()

    revoked = await revoke_user_session(db, token, settings)

    assert revoked is True
    assert session.revoked_at is not None
    db.commit.assert_awaited_once()


async def test_revoke_user_session_rejects_invalid_token():
    from app.auth.service import revoke_user_session

    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost:5432/test",
        rabbitmq_url="amqp://test:test@localhost:5672/test",
        jwt_secret_key="x" * 32,
        smtp_host="localhost",
        smtp_username="test",
        smtp_password="test",
        smtp_from_address="test@example.com",
    )

    db = MagicMock()
    db.execute = AsyncMock()
    db.commit = AsyncMock()

    revoked = await revoke_user_session(db, "invalid-token", settings)

    assert revoked is False
    db.execute.assert_not_awaited()
    db.commit.assert_not_awaited()


async def test_register_user_normalizes_email_and_hashes_password():
    from app.auth.security import verify_password
    from app.auth.service import register_user

    db = MagicMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    user = await register_user(
        db,
        "  USER@Example.COM ",
        "a-long-and-correct-passphrase",
        "  Example User  ",
    )

    assert user.email == "user@example.com"
    assert user.full_name == "Example User"
    assert user.password_hash != "a-long-and-correct-passphrase"
    assert verify_password(
        "a-long-and-correct-passphrase",
        user.password_hash,
    )
    db.add.assert_called_once_with(user)
    db.commit.assert_awaited_once()
    db.refresh.assert_awaited_once_with(user)


async def test_register_user_allows_missing_full_name():
    from app.auth.service import register_user

    db = MagicMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    user = await register_user(
        db,
        "user@example.com",
        "a-long-and-correct-passphrase",
    )

    assert user.full_name is None
    assert user.email == "user@example.com"
    db.commit.assert_awaited_once()
