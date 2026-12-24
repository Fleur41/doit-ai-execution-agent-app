"""Domain errors and the single JSON error envelope used by every endpoint."""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.core.logging import request_id_var

log = logging.getLogger("doit.errors")


class AppError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None, details: object = None):
        super().__init__(message)
        self.message = message
        self.code = code or self.code
        self.details = details


class NotFound(AppError):
    status, code = 404, "not_found"


class Conflict(AppError):
    status, code = 409, "conflict"


class Unauthorized(AppError):
    status, code = 401, "unauthorized"


class RateLimited(AppError):
    status, code = 429, "rate_limited"


class ServiceUnavailable(AppError):
    status, code = 503, "service_unavailable"


def _response(status: int, code: str, message: str, details: object = None) -> JSONResponse:
    body = {"code": code, "message": message, "details": details, "request_id": request_id_var.get()}
    return JSONResponse({"error": jsonable_encoder(body)}, status_code=status)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def _app(_: Request, exc: AppError):
        return _response(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    def _validation(_: Request, exc: RequestValidationError):
        # Never echo `input`: it can contain passwords.
        details = [{"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"]} for e in exc.errors()]
        return _response(422, "validation_error", "Some fields are invalid.", details)

    @app.exception_handler(HTTPException)
    def _http(_: Request, exc: HTTPException):
        return _response(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(Exception)
    def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled error", exc_info=exc)
        return _response(500, "internal_error", "Something went wrong on our side.")
