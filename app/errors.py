"""Centralised error handling.

Every error leaving the API uses one consistent JSON envelope so the
frontend (and any other client) can render it reliably:

    {
      "error": {
        "code": "rate_limited",
        "message": "Rate limit exceeded for user",
        "details": [ ... optional, field-level info ... ]
      }
    }
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

try:  # Prisma may not be generated yet in some tooling contexts.
    from prisma.errors import PrismaError, UniqueViolationError
except Exception:  # pragma: no cover - defensive import
    class PrismaError(Exception):
        ...

    class UniqueViolationError(PrismaError):
        ...


logger = logging.getLogger("app.errors")

# Map HTTP status codes to short, stable machine-readable error codes.
_STATUS_CODE_MAP = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    422: "validation_error",
    429: "rate_limited",
}


def _envelope(
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return JSONResponse(status_code=status_code, content={"error": error})


async def _http_exception_handler(
    _request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    code = _STATUS_CODE_MAP.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return _envelope(exc.status_code, code, message)


async def _validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    details: list[dict[str, Any]] = []
    for err in exc.errors():
        # Drop the leading "body"/"query" location element for readability.
        loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query")]
        details.append(
            {
                "field": ".".join(loc) or "request",
                "message": err.get("msg", "invalid value"),
            }
        )
    return _envelope(
        422,
        "validation_error",
        "One or more fields are invalid.",
        details=details,
    )


async def _unique_violation_handler(
    _request: Request, exc: UniqueViolationError
) -> JSONResponse:
    return _envelope(
        409,
        "conflict",
        "A record with the same unique value already exists.",
    )


async def _prisma_exception_handler(
    _request: Request, exc: PrismaError
) -> JSONResponse:
    logger.exception("Database error", exc_info=exc)
    return _envelope(
        503,
        "database_error",
        "The database is unavailable or the request could not be completed.",
    )


async def _unhandled_exception_handler(
    _request: Request, exc: Exception
) -> JSONResponse:
    logger.exception("Unhandled error", exc_info=exc)
    return _envelope(
        500,
        "internal_error",
        "An unexpected error occurred. Please try again.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Wire all handlers onto the FastAPI app. Order: specific -> generic."""
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
    app.add_exception_handler(UniqueViolationError, _unique_violation_handler)
    app.add_exception_handler(PrismaError, _prisma_exception_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)
