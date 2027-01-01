import logging
import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import activity, folders, rules, tools
from app.core.security import ALLOWED_ORIGINS, Guard
from app.runtime import watcher

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    watcher.start()
    yield
    watcher.stop()


def create_app(token: str) -> FastAPI:
    app = FastAPI(title="ValidFlow", lifespan=lifespan, docs_url=None, redoc_url=None)
    # Added last runs first: CORS has to answer preflight requests, which carry no token.
    app.add_middleware(Guard, token=token)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    for module in (rules, folders, activity, tools):
        app.include_router(module.router)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": rules.first_message(e.errors())}, 422)

    @app.exception_handler(Exception)
    async def crashed(_: Request, e: Exception) -> JSONResponse:
        log.exception("Unhandled error", exc_info=e)
        return JSONResponse({"detail": "Something went wrong. Details are in the log"}, 500)

    @app.get("/status")
    async def status() -> dict[str, object]:
        return {"status": "success", "api": 2}

    return app


# Used by `uvicorn app.main:app`. Without a token from outside, nobody can connect.
app = create_app(os.environ.get("VALIDFLOW_TOKEN") or secrets.token_urlsafe(32))
