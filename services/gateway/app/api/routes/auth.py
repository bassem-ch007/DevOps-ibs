from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.schemas import AuthenticatedUserResponse, LoginRequest, RegisterRequest
from app.auth.service import authenticate_user, create_user_session, register_user
from app.config import Settings
from app.db.dependencies import get_db

router = APIRouter(prefix="/auth", tags=["authentication"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


def get_request_settings(request: Request) -> Settings:
    return request.app.state.settings


RequestSettings = Annotated[Settings, Depends(get_request_settings)]


@router.post(
    "/register",
    response_model=AuthenticatedUserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    db: DbSession,
) -> AuthenticatedUserResponse:
    try:
        user = await register_user(
            db,
            payload.email,
            payload.password.get_secret_value(),
            payload.full_name,
        )
    except IntegrityError as exc:
        await db.rollback()

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )
        if constraint_name != "uq_users_email":
            raise

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from None

    return AuthenticatedUserResponse(
        id=str(user.id),
        email=user.email,
        is_active=user.is_active,
    )


@router.post("/login", response_model=AuthenticatedUserResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: DbSession,
    settings: RequestSettings,
) -> AuthenticatedUserResponse:
    user = await authenticate_user(
        db,
        payload.email,
        payload.password.get_secret_value(),
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    _, token = await create_user_session(db, user, settings)

    response.set_cookie(
        key="access_token",
        value=token,
        max_age=settings.session_lifetime_days * 86400,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )

    return AuthenticatedUserResponse(
        id=str(user.id),
        email=user.email,
        is_active=user.is_active,
    )


async def get_current_user(
    request: Request,
    db: DbSession,
    settings: RequestSettings,
) -> User:
    from app.auth.service import get_authenticated_user

    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    user = await get_authenticated_user(db, token, settings)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    return user



@router.get("/me", response_model=AuthenticatedUserResponse)
async def get_me(
    user: Annotated[User, Depends(get_current_user)],
) -> AuthenticatedUserResponse:
    return AuthenticatedUserResponse(
        id=str(user.id),
        email=user.email,
        is_active=user.is_active,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    db: DbSession,
    settings: RequestSettings,
) -> Response:
    from app.auth.service import revoke_user_session

    token = request.cookies.get("access_token")
    if token:
        await revoke_user_session(db, token, settings)

    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=True,
        samesite="lax",
    )

    response.status_code = status.HTTP_204_NO_CONTENT
    return response
