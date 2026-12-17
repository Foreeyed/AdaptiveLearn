import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

ERROR_MESSAGES: dict[int, tuple[str, str]] = {
    400: ("BAD_REQUEST", "Некорректный запрос"),
    401: ("UNAUTHORIZED", "Требуется авторизация"),
    403: ("FORBIDDEN", "Доступ запрещён"),
    404: ("NOT_FOUND", "Ресурс не найден"),
    405: ("METHOD_NOT_ALLOWED", "Метод не поддерживается"),
    409: ("CONFLICT", "Конфликт данных"),
    422: ("VALIDATION_ERROR", "Проверьте введённые данные"),
    429: ("RATE_LIMITED", "Слишком много запросов"),
    500: ("INTERNAL_ERROR", "Внутренняя ошибка сервера"),
    503: ("SERVICE_UNAVAILABLE", "Сервис временно недоступен"),
}

# Explicit HTTPException.detail is shown to clients for these statuses only.
# Details on 500 must never leak driver messages, SQL or tracebacks.
_DETAIL_STATUSES = frozenset({400, 401, 403, 404, 405, 409, 422, 429, 503})


def error_payload(code: str, message: str, details: list | None = None) -> dict:
    """Return the unified error envelope described in the API specification."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or [],
        }
    }


def _default_http_detail(status_code: int) -> str | None:
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return None


def _resolve_detail(status_code: int, detail: object) -> tuple[str | None, list]:
    """Preserve useful business details, ignore framework default phrases."""
    if status_code not in _DETAIL_STATUSES or not detail:
        return None, []

    if isinstance(detail, str):
        default_detail = _default_http_detail(status_code)
        if detail == default_detail:
            return None, []
        return detail, []

    if isinstance(detail, list):
        return None, detail

    return None, [detail]


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    code, message = ERROR_MESSAGES.get(
        exc.status_code, ("HTTP_ERROR", "Ошибка запроса")
    )
    detail_message, details = _resolve_detail(exc.status_code, exc.detail)
    if detail_message:
        message = detail_message

    headers = dict(getattr(exc, "headers", None) or {})
    if exc.status_code == 401:
        headers.setdefault("WWW-Authenticate", "Bearer")

    return JSONResponse(
        status_code=exc.status_code,
        content=error_payload(code, message, details),
        headers=headers or None,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    code, message = ERROR_MESSAGES[422]
    details = [
        {
            "field": ".".join(str(part) for part in error.get("loc", [])),
            "message": error.get("msg", ""),
            "type": error.get("type", ""),
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=error_payload(code, message, details),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled %s in %s", type(exc).__name__, request.method)
    code, message = ERROR_MESSAGES[500]
    return JSONResponse(
        status_code=500,
        content=error_payload(code, message),
        headers={"Cache-Control": "no-store"},
    )


def register_exception_handlers(application: FastAPI) -> None:
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(
        RequestValidationError, validation_exception_handler
    )
    application.add_exception_handler(Exception, unhandled_exception_handler)
