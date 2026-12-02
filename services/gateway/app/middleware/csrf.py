from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "x-csrf-token"


class CSRFMiddleware(BaseHTTPMiddleware):
    """Require a trusted browser origin and custom header for mutations."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method in SAFE_METHODS:
            return await call_next(request)

        settings = request.app.state.settings
        origin = request.headers.get("origin")

        if origin not in settings.allowed_origins:
            return JSONResponse(
                status_code=403,
                content={"detail": "Untrusted or missing request origin"},
            )

        if CSRF_HEADER not in request.headers:
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF token header required"},
            )

        return await call_next(request)
