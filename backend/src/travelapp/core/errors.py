"""Unified error responses (docs/architecture.md section 7).

Every error leaves the API as
    {"error": {"code": "PHOTO_NOT_FOUND", "message": "..."}}
plus a `details` list for validation errors only. Services raise `AppError`
(or a subclass); they never build HTTP responses themselves.
"""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    """An expected error with a stable machine-readable code.

    raise AppError("PHOTO_NOT_FOUND", "Photo not found", status_code=404)
    """

    def __init__(self, code: str, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


# Framework errors (unknown path, wrong method...) mapped to our codes.
_HTTP_CODES = {
    status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
    status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
    status.HTTP_403_FORBIDDEN: "FORBIDDEN",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
}

INTERNAL_ERROR_BODY = {"error": {"code": "INTERNAL_ERROR", "message": "Internal server error"}}


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    details: list[dict[str, str]] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return JSONResponse({"error": error}, status_code=status_code, headers=headers)


async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message)


async def _handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_CODES.get(exc.status_code, "HTTP_ERROR")
    # A generic message per status: never echo framework or exception detail.
    try:
        message = HTTPStatus(exc.status_code).phrase.capitalize()
    except ValueError:  # a non-standard status code
        message = "Error"
    return error_response(exc.status_code, code, message, headers=exc.headers)


async def _handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = []
    for err in exc.errors():
        if err["type"] == "json_invalid":
            # loc is ("body", <character position>): not a field name.
            details.append({"field": "body", "issue": "Invalid JSON"})
            continue
        # Drop the "body"/"query"/... prefix; never include the submitted value.
        location = [str(part) for part in err["loc"][1:]] or [str(err["loc"][0])]
        details.append({"field": ".".join(location), "issue": str(err["msg"])})
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "VALIDATION_ERROR",
        "Invalid request",
        details=details,
    )


def register_error_handlers(app: FastAPI) -> None:
    """Unexpected exceptions (500) are handled in RequestContextMiddleware."""
    app.exception_handler(AppError)(_handle_app_error)
    app.exception_handler(StarletteHTTPException)(_handle_http_error)
    app.exception_handler(RequestValidationError)(_handle_validation_error)
