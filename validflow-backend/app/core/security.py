"""Keep everything except the ValidFlow window away from the local API.

The engine can move files, so a web page that merely guesses the port must get nowhere.
"""

import secrets
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LOCAL_HOSTS = {"127.0.0.1", "localhost"}
ALLOWED_ORIGINS = [
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
OPEN_PATHS = {"/status"}


class Guard:
    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app, self.token = app, token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        # A foreign host name here means DNS rebinding.
        if urlsplit(f"//{headers.get('host', '')}").hostname not in LOCAL_HOSTS:
            await JSONResponse({"detail": "Forbidden"}, 403)(scope, receive, send)
            return
        given = headers.get("authorization", "").removeprefix("Bearer ")
        if scope["path"] not in OPEN_PATHS and not secrets.compare_digest(
            given.encode(), self.token.encode()
        ):
            await JSONResponse({"detail": "Not authorised"}, 401)(scope, receive, send)
            return
        await self.app(scope, receive, send)
