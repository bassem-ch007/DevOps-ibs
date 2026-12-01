from starlette.middleware.cors import CORSMiddleware


class SettingsCORSMiddleware:
    """Apply Starlette CORS using origins loaded during application startup."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        application = scope.get("app")
        settings = getattr(
            getattr(application, "state", None),
            "settings",
            None,
        )

        if settings is None:
            await self.app(scope, receive, send)
            return

        cors_app = CORSMiddleware(
            self.app,
            allow_origins=settings.allowed_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Content-Type", "X-CSRF-Token"],
        )

        await cors_app(scope, receive, send)
