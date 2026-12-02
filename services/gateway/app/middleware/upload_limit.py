"""Rejects oversized POST /jobs bodies before FastAPI buffers the multipart form.

The route itself enforces the exact 24,000,000-byte file limit; this guard only stops
clients from streaming far more than that (the multipart envelope adds a little).
"""

from starlette.responses import JSONResponse

ENVELOPE_ALLOWANCE = 1024 * 1024


class _TooLarge(Exception):
    pass


class UploadSizeLimitMiddleware:
    def __init__(self, app, path: str = "/jobs") -> None:
        self.app = app
        self.path = path

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"].rstrip("/") != self.path
        ):
            await self.app(scope, receive, send)
            return

        settings = getattr(getattr(scope.get("app"), "state", None), "settings", None)
        if settings is None:
            await self.app(scope, receive, send)
            return
        limit = settings.max_upload_bytes + ENVELOPE_ALLOWANCE
        # Connection: close, so a client still streaming a huge body is not left hanging.
        too_large = JSONResponse(
            status_code=413,
            headers={"Connection": "close"},
            content={
                "detail": f"Audio exceeds the {settings.max_upload_bytes:,} byte upload limit"
            },
        )

        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                if int(declared) > limit:
                    await too_large(scope, receive, send)
                    return
            except ValueError:
                pass

        received = 0
        response_started = False

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _TooLarge
            return message

        async def tracking_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not response_started:
                await too_large(scope, receive, send)
