def test_me_requires_authentication(api_client):
    response = api_client.get("/auth/me")

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Authentication required"
    }


def test_login_sets_secure_http_only_cookie(api_client, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.api.routes import auth as auth_routes

    user = SimpleNamespace(
        id=uuid4(),
        email="user@example.com",
        is_active=True,
    )

    authenticate = AsyncMock(return_value=user)
    create_session = AsyncMock(return_value=(SimpleNamespace(), "test.jwt.token"))

    monkeypatch.setattr(
        auth_routes,
        "authenticate_user",
        authenticate,
    )
    monkeypatch.setattr(
        auth_routes,
        "create_user_session",
        create_session,
    )

    response = api_client.post(
        "/auth/login",
        headers={
            "Origin": "https://app.lithoapp.online",
            "X-CSRF-Token": "test-csrf-token",
        },
        json={
            "email": "user@example.com",
            "password": "correct-password",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(user.id),
        "email": "user@example.com",
        "is_active": True,
    }

    cookie = response.headers["set-cookie"].lower()
    assert "access_token=test.jwt.token" in cookie
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=lax" in cookie

    authenticate.assert_awaited_once()
    create_session.assert_awaited_once()


def test_login_rejects_invalid_credentials(api_client, monkeypatch):
    from unittest.mock import AsyncMock

    from app.api.routes import auth as auth_routes

    authenticate = AsyncMock(return_value=None)
    create_session = AsyncMock()

    monkeypatch.setattr(
        auth_routes,
        "authenticate_user",
        authenticate,
    )
    monkeypatch.setattr(
        auth_routes,
        "create_user_session",
        create_session,
    )

    response = api_client.post(
        "/auth/login",
        headers={
            "Origin": "https://app.lithoapp.online",
            "X-CSRF-Token": "test-csrf-token",
        },
        json={
            "email": "unknown@example.com",
            "password": "wrong-password",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Invalid email or password"
    }
    assert "set-cookie" not in response.headers

    authenticate.assert_awaited_once()
    create_session.assert_not_awaited()


def test_me_returns_authenticated_user(api_client):
    from types import SimpleNamespace
    from uuid import uuid4

    from app.api.routes.auth import get_current_user

    user = SimpleNamespace(
        id=uuid4(),
        email="user@example.com",
        is_active=True,
    )

    async def override_current_user():
        return user

    from app.main import app

    app.dependency_overrides[get_current_user] = override_current_user

    try:
        response = api_client.get("/auth/me")

        assert response.status_code == 200
        assert response.json() == {
            "id": str(user.id),
            "email": "user@example.com",
            "is_active": True,
        }
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_logout_revokes_session_and_clears_cookie(
    api_client,
    monkeypatch,
):
    from unittest.mock import AsyncMock

    revoke = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "app.auth.service.revoke_user_session",
        revoke,
    )

    response = api_client.post(
        "/auth/logout",
        headers={
            "Cookie": "access_token=test.jwt.token",
            "Origin": "https://app.lithoapp.online",
            "X-CSRF-Token": "test-csrf-token",
        },
    )

    assert response.status_code == 204
    assert response.content == b""

    cookie = response.headers["set-cookie"].lower()
    assert "access_token=" in cookie
    assert "max-age=0" in cookie
    assert "httponly" in cookie
    assert "secure" in cookie

    revoke.assert_awaited_once()


def test_logout_without_cookie_still_clears_cookie(api_client):
    response = api_client.post(
        "/auth/logout",
        headers={
            "Origin": "https://app.lithoapp.online",
            "X-CSRF-Token": "test-csrf-token",
        },
    )

    assert response.status_code == 204
    assert response.content == b""

    cookie = response.headers["set-cookie"].lower()
    assert "access_token=" in cookie
    assert "max-age=0" in cookie
    assert "httponly" in cookie
    assert "secure" in cookie


def test_login_rejects_missing_origin(api_client):
    response = api_client.post(
        "/auth/login",
        headers={"X-CSRF-Token": "test-csrf-token"},
        json={
            "email": "user@example.com",
            "password": "correct-password",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Untrusted or missing request origin"


def test_login_rejects_untrusted_origin(api_client):
    response = api_client.post(
        "/auth/login",
        headers={
            "Origin": "https://evil.example",
            "X-CSRF-Token": "test-csrf-token",
        },
        json={
            "email": "user@example.com",
            "password": "correct-password",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Untrusted or missing request origin"


def test_login_rejects_missing_csrf_header(api_client):
    response = api_client.post(
        "/auth/login",
        headers={"Origin": "https://app.lithoapp.online"},
        json={
            "email": "user@example.com",
            "password": "correct-password",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF token header required"


def test_register_creates_account_without_authentication_cookie(
    api_client,
    monkeypatch,
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.api.routes import auth as auth_routes

    user = SimpleNamespace(
        id=uuid4(),
        email="user@example.com",
        is_active=True,
    )
    register = AsyncMock(return_value=user)
    monkeypatch.setattr(auth_routes, "register_user", register)

    response = api_client.post(
        "/auth/register",
        headers={
            "Origin": "https://app.lithoapp.online",
            "X-CSRF-Token": "test-csrf-token",
        },
        json={
            "email": "USER@example.com",
            "password": "a-long-and-correct-passphrase",
            "full_name": "Example User",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": str(user.id),
        "email": user.email,
        "is_active": True,
    }
    assert "set-cookie" not in response.headers
    register.assert_awaited_once()


def test_register_rejects_duplicate_email(
    api_client,
    monkeypatch,
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from sqlalchemy.exc import IntegrityError

    from app.api.routes import auth as auth_routes

    duplicate_email_error = IntegrityError(
        "INSERT",
        {},
        SimpleNamespace(
            diag=SimpleNamespace(constraint_name="uq_users_email")
        ),
    )
    register = AsyncMock(side_effect=duplicate_email_error)
    monkeypatch.setattr(auth_routes, "register_user", register)

    response = api_client.post(
        "/auth/register",
        headers={
            "Origin": "https://app.lithoapp.online",
            "X-CSRF-Token": "test-csrf-token",
        },
        json={
            "email": "user@example.com",
            "password": "a-long-and-correct-passphrase",
        },
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "An account with this email already exists"
    }


def test_register_rejects_short_password(api_client):
    response = api_client.post(
        "/auth/register",
        headers={
            "Origin": "https://app.lithoapp.online",
            "X-CSRF-Token": "test-csrf-token",
        },
        json={
            "email": "user@example.com",
            "password": "too-short",
        },
    )

    assert response.status_code == 422


def test_login_schema_preserves_password_whitespace():
    from app.auth.schemas import LoginRequest

    password = "  valid passphrase  "
    request = LoginRequest(
        email="  USER@example.com  ",
        password=password,
    )

    assert request.password.get_secret_value() == password
    assert str(request.email) == "USER@example.com"


def test_register_schema_preserves_password_and_trims_full_name():
    from app.auth.schemas import RegisterRequest

    password = "  valid passphrase  "
    request = RegisterRequest(
        email="  USER@example.com  ",
        password=password,
        full_name="  Example User  ",
    )

    assert request.password.get_secret_value() == password
    assert str(request.email) == "USER@example.com"
    assert request.full_name == "Example User"


def test_register_does_not_hide_unrelated_integrity_errors(
    api_client,
    monkeypatch,
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    import pytest
    from sqlalchemy.exc import IntegrityError

    from app.api.routes import auth as auth_routes

    database_error = IntegrityError(
        "INSERT",
        {},
        SimpleNamespace(
            diag=SimpleNamespace(constraint_name="some_other_constraint")
        ),
    )
    register = AsyncMock(side_effect=database_error)
    monkeypatch.setattr(auth_routes, "register_user", register)

    with pytest.raises(IntegrityError):
        api_client.post(
            "/auth/register",
            headers={
                "Origin": "https://app.lithoapp.online",
                "X-CSRF-Token": "test-csrf-token",
            },
            json={
                "email": "user@example.com",
                "password": "a-long-and-correct-passphrase",
            },
        )
