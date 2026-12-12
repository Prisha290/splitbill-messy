from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class NotFound(LookupError):
    """A group (or other resource) does not exist. Answered with 404."""


class BadRequest(ValueError):
    """The client sent something the spec refuses. Answered with 400."""


def _respond(status_code: int, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": str(error)})


def register_handlers(application: FastAPI) -> None:
    """Map our own errors to their status codes. Real crashes stay real 500s."""

    @application.exception_handler(NotFound)
    async def _not_found(_request: Request, error: NotFound) -> JSONResponse:
        return _respond(404, error)

    @application.exception_handler(BadRequest)
    async def _bad_request(_request: Request, error: BadRequest) -> JSONResponse:
        return _respond(400, error)
